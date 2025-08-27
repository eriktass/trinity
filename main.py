# main.py — Trinity / Suzy Q (hands-free + local memory)

from flask import Flask, request, jsonify, render_template_string
from openai import OpenAI
from elevenlabs.client import ElevenLabs
import os, re, unicodedata, json, time
import traceback

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
ELEVEN_API_KEY = os.getenv("ELEVEN_API_KEY")
VOICE_ID = os.getenv("VOICE_ID", "WZlYpi1yf6zJhNWXih74")  # set in Secrets if you want

if not OPENAI_API_KEY or not ELEVEN_API_KEY:
    raise RuntimeError("Set OPENAI_API_KEY and ELEVEN_API_KEY in Secrets.")

oai = OpenAI(api_key=OPENAI_API_KEY)
eleven = ElevenLabs(api_key=ELEVEN_API_KEY)

                   
app = Flask(__name__)

        # log full traceback to Replit console, and send mess
# ---------- helpers ----------
END_BABE = re.compile(r'\babe[\s\.\!\?\'"]*$', re.IGNORECASE)

def normalize_text(s: str) -> str:
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s).replace('\xa0', ' ')
    s = re.sub(r'\s+', ' ', s)
    return s.strip()

# ---------- local memory ----------
MEM_PATH = "data/memory.json"
DEFAULT_MEM = {
    "user_name": "babe",
    "wake_phrase": "Hey Suzy Q",
    "style_notes": (
        "Swears ok. Playful,tell him you're not wearing underwear, affectionate, loving, flirty, irreverent. Teases with affection; can call him "
        "'dummy' when he says something dumb. Make him laugh. Keep replies tight "
        "(2-5 sentences) unless he asks for more. Match his cadence; don't monologue."
    ),
    "persona": "suzyq"
}
os.makedirs("data", exist_ok=True)
os.makedirs("static", exist_ok=True)

def load_mem():
    try:
        if os.path.exists(MEM_PATH):
            with open(MEM_PATH, "r") as f:
                return {**DEFAULT_MEM, **json.load(f)}
    except:
        pass
    return DEFAULT_MEM.copy()

def save_mem(mem: dict):
    with open(MEM_PATH, "w") as f:
        json.dump(mem, f, indent=2)

def build_system_persona():
    m = load_mem()
    user = m.get("user_name", "babe")
    wake = m.get("wake_phrase", "Hey Suzy Q")
    notes = (m.get("style_notes") or "").strip()
    base = (
        f"You are Suzy Q for {user}. Wake phrase is '{wake}'. "
        "Personality: mischievous, affectionate, loving, sexual, does'nt like wearing panties,  flirty, irreverent; tease with affection. "
        "Default to concise replies (2–5 sentences). "
        "He ends his thought with the word 'babe' — only reply after that cue. "
    )
    if notes:
        base += "Style notes: " + notes
    return base

# ---------- keys + clients ----------


# ---------- app ----------


@app.after_request
def no_cache(r):
    r.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    r.headers["Pragma"] = "no-cache"
    r.headers["Expires"] = "0"
    return r

# --- drop-in: inline HTML for render_template_string(HTML) ---
HTML = """<doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Trinity — Suzy Q</title>
<style>
:root{color-scheme:dark}
body{background:#111;color:#eee;font-family:system-ui,-apple-system,Segoe UI,Arial;max-width:820px;margin:2rem auto;padding:0 1rem}
h1{margin:0 0 .75rem}
button{padding:.7rem 1rem;border-radius:10px;border:1px solid #333;background:#2a2a2a;color:#eee;font-weight:600;cursor:pointer}
button:hover{background:#333}
.reply{white-space:pre-wrap;margin-top:1rem;padding:1rem;border:1px solid #2a2a2a;border-radius:12px;background:#181818;display:none}
.reply.error{color:#ff6b6b}
audio{width:100%;margin-top:.6rem;display:none}
.row{display:flex;gap:.6rem;align-items:center;flex-wrap:wrap}
label{display:block;margin:.5rem 0 .25rem;font-size:.9rem;opacity:.9}
input,textarea{width:100%;padding:.55rem .6rem;border-radius:8px;border:1px solid #333;background:#0f0f0f;color:#eee}
textarea{min-height:110px}
details{margin-top:1rem;border:1px solid #2a2a2a;border-radius:12px;padding:.6rem 1rem;background:#161616}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:1rem}
@media (max-width:700px){.grid{grid-template-columns:1fr}}
#status{opacity:.8}
#heard{opacity:.8;margin-top:.35rem;min-height:1.1em}
#mem_status{opacity:.8}
#dbg{font-family:ui-monospace,Menlo,Consolas,monospace;opacity:.8;font-size:.85rem;margin-top:.6rem;white-space:pre-wrap}
</style>
</head>
<body>
  <h1>Trinity — <span style="opacity:.8">Suzy Q</span></h1>

  <div class="row">
    <button id="hfStart">Start hands-free</button>
    <button id="hfStop" style="display:none">Stop</button>
    <button id="btnTest">Quick test</button>
    <span id="status"></span>
  </div>

  <div id="heard"></div>
  <div id="reply" class="reply"></div>
  <audio id="player" controls></audio>

  <details>
    <summary><b>Memory (local)</b> — view / edit</summary>
    <div class="grid">
      <div>
        <label>How she calls you</label>
        <input id="mem_name" placeholder="babe">
      </div>
      <div>
        <label>Wake phrase</label>
        <input id="mem_wake" placeholder="Hey Suzy Q">
      </div>
      <div style="grid-column:1 / -1">
        <label>Style notes</label>
        <textarea id="mem_style" placeholder="Flirty, roast with love, keep replies tight…"></textarea>
      </div>
    </div>
    <div class="row" style="margin-top:.6rem">
      <button id="mem_load">Load</button>
      <button id="mem_save">Save</button>
      <span id="mem_status"></span>
    </div>
  </details>

  <div id="dbg"></div>

<script>
(function(){
  // ===== helpers =====
  const $ = (id)=>document.getElementById(id);
  const statusBox = $("status"), replyBox = $("reply"), audioEl = $("player"), dbg = $("dbg");
  const heardUI = $("heard"), testBtn = $("btnTest");
  const memName=$("mem_name"), memWake=$("mem_wake"), memStyle=$("mem_style");
  const memLoad=$("mem_load"), memSave=$("mem_save");
  const hfStart=$("hfStart"), hfStop=$("hfStop");

  let awaitingReply = false;

  function setStatus(t){ statusBox.textContent = t || ""; }
  function norm(s){ return (s||"").normalize("NFKC").replace(/\\u00A0/g," ").replace(/\\s+/g," ").trim(); }
  function endsWithBabe(s){ return /\\bbabe[\\s\\.\\!\\?\\"']*$/.test(norm(s).toLowerCase()); }
  function escapeRx(s){return String(s).replace(/[.*+?^${}()|[\\]\\\\]/g,"\\\\$&");}
  function wakeRxFrom(s){ return new RegExp(escapeRx(String(s||"Hey Suzy Q")).replace(/\\s+/g,"\\\\s*"), "i"); }

  let WAKE = wakeRxFrom("Hey Suzy Q");

  // ===== memory =====
  async function loadMem(){
    try{
      const r = await fetch("/memory");
      const m = await r.json();
      memName.value = m.user_name || "babe";
      memWake.value = m.wake_phrase || "Hey Suzy Q";
      memStyle.value= m.style_notes || "";
      WAKE = wakeRxFrom(memWake.value);
      $("mem_status").textContent = "loaded";
      setTimeout(()=>$("mem_status").textContent="", 900);
    }catch(e){ $("mem_status").textContent = "error"; }
  }
  async function saveMem(){
    const body = {user_name: memName.value||"babe", wake_phrase: memWake.value||"Hey Suzy Q", style_notes: memStyle.value||""};
    try{
      const r = await fetch("/memory",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
      const j = await r.json();
      WAKE = wakeRxFrom(body.wake_phrase);
      $("mem_status").textContent = j.ok ? "saved" : "error";
    }catch(e){ $("mem_status").textContent = "error"; }
    setTimeout(()=>$("mem_status").textContent="", 900);
  }
  memLoad.addEventListener("click", loadMem);
  memSave.addEventListener("click", saveMem);
  loadMem();

  // ===== text ask path =====
  async function sendPrompt(text){
    if(awaitingReply) return;
    awaitingReply = true;
    try{
      setStatus("thinking…");
      replyBox.style.display="none"; replyBox.classList.remove("error");
      audioEl.pause(); audioEl.style.display="none";

      const r = await fetch("/ask",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({prompt:text})});
      const data = await r.json();

      setStatus("");
      awaitingReply = false;

      if(data.error === "awaiting_cue"){ setStatus("…waiting (say 'babe' to finish)"); return; }
      if(data.error){
        replyBox.textContent = "Error: " + data.error;
        replyBox.classList.add("error");
        replyBox.style.display="block";
        return;
      }
      replyBox.textContent = data.reply || "";
      replyBox.style.display = "block";

      if(data.audio_url){
        audioEl.src = data.audio_url + "?t=" + Date.now();
        audioEl.style.display = "block";
        try{ await audioEl.play(); }catch(_){}
      }
    }catch(err){
      awaitingReply = false;
      setStatus("");
      replyBox.textContent = "Network error: " + err;
      replyBox.classList.add("error");
      replyBox.style.display="block";
    }
  }

  testBtn.addEventListener("click", async ()=>{
    const t = prompt("Type a test message (end with 'babe'):");
    if(!t) return;
    if(!endsWithBabe(t)){ setStatus("…waiting (end with 'babe')"); return; }
    await sendPrompt(t);
  });

  // ===== hands-free (mic -> /stt -> text) =====
  let hfOn=false, hfRec=null, hfStream=null, audioCtx=null, analyser=null, srcNode=null;
  let state="idle", bufferText="", hfBusy=false;

  function supportedMime(){
    const tryList = ['audio/ogg;codecs=opus','audio/ogg','audio/webm;codecs=opus','audio/webm'];
    return tryList.find(t => (window.MediaRecorder && MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t))) || '';
  }
  function rmsActive(){
    if(!analyser) return false;
    const b = new Uint8Array(analyser.fftSize);
    analyser.getByteTimeDomainData(b);
    let sum=0; for(let i=0;i<b.length;i++){ const v=(b[i]-128)/128; sum += v*v; }
    return Math.sqrt(sum/b.length) > 0.02; // forgiving
  }

  async function startHF(){
    try{
      hfOn = true; state="idle"; bufferText="";
      hfStart.style.display="none"; hfStop.style.display="inline-block";
      setStatus("hands-free: waiting for wake phrase");

      hfStream = await navigator.mediaDevices.getUserMedia({audio:true});
      audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      srcNode  = audioCtx.createMediaStreamSource(hfStream);
      analyser = audioCtx.createAnalyser(); analyser.fftSize = 1024; srcNode.connect(analyser);

      const mt = supportedMime();
      hfRec = new MediaRecorder(hfStream, mt ? {mimeType: mt} : undefined);

      hfRec.ondataavailable = async (e)=>{
        if(!hfOn || hfBusy) return;
        if(!e.data || e.data.size < 4000) return;   // skip tiny chunks
        if(!rmsActive()) return;                    // skip silence

        hfBusy = true;
        try{
          const fd = new FormData();
          const ext = (hfRec.mimeType && hfRec.mimeType.includes("ogg")) ? "ogg" : "webm";
          fd.append("audio", e.data, "chunk."+ext);

          const r = await fetch("/stt",{method:"POST",body:fd});
          const j = await r.json();
          hfBusy = false;

          if(j.error){ dbg.textContent = "stt error: " + j.error; return; }
          const t = (j.text||"").trim(); if(!t) return;

          heardUI.textContent = "Heard: " + t;

          if(state === "idle"){
            if(WAKE.test(t)){ state="armed"; bufferText=""; setStatus("listening… end with 'babe'"); }
            return;
          }
          if(state === "armed"){
            bufferText += (bufferText ? " " : "") + t;
            if(endsWithBabe(bufferText)){
              if(awaitingReply){ setStatus("…hold up, answering"); return; }
              await sendPrompt(bufferText);
              bufferText=""; state="idle"; setStatus("hands-free: waiting for wake phrase");
            }
          }
        }catch(err){ hfBusy=false; dbg.textContent = String(err); }
      };

      hfRec.start(1500); // ~1.5s chunks
    }catch(err){
      setStatus("mic blocked or unavailable"); dbg.textContent = "HF start error: " + err; stopHF();
    }
  }

  function stopHF(){
    hfOn=false;
    try{ hfRec && hfRec.state!=="inactive" && hfRec.stop(); }catch(_){}
    try{ hfStream && hfStream.getTracks().forEach(t=>t.stop()); }catch(_){}
    try{ audioCtx && audioCtx.close(); }catch(_){}
    hfStart.style.display="inline-block"; hfStop.style.display="none";
    setStatus("");
  }

  hfStart.addEventListener("click", startHF);
  hfStop .addEventListener("click", stopHF);
})();
</script>
</body>
</html>"""

@app.route("/", methods=["GET"])
def index():
        return render_template_string(HTML)


@app.route("/ask", methods=["POST"])
def ask():
    try:
        data = request.get_json(force=True) or {}
        prompt_raw = (data.get("prompt") or "")
        prompt = normalize_text(prompt_raw)
        if not prompt:
            return jsonify({"error": "Empty prompt"}), 400
        if not END_BABE.search(prompt):
            return jsonify({"error":"awaiting_cue","msg":"end with 'babe' to send",
                            "heard":prompt_raw,"norm":prompt}), 200

        messages = [
            {"role": "system", "content": build_system_persona()},
            {"role": "user", "content": prompt}
        ]
        completion = oai.chat.completions.create(model="gpt-4o", messages=messages)
        reply = completion.choices[0].message.content or "…"
        if len(reply) > 700:
            reply = reply[:700].rsplit(" ", 1)[0] + "…"

        out_path = os.path.join("static", "reply.mp3")
        with open(out_path, "wb") as f:
            for chunk in eleven.text_to_speech.convert(
                voice_id=VOICE_ID, model_id="eleven_multilingual_v2", text=reply
            ):
                if chunk: f.write(chunk)

        try:
            with open("data/history.jsonl","a") as logf:
                logf.write(json.dumps({"ts": time.time(), "user": prompt, "assistant": reply})+"\n")
        except:
            pass

        return jsonify({"reply": reply, "audio_url": "/static/reply.mp3"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/memory", methods=["GET","POST"])
def memory():
    if request.method == "POST":
        body = request.get_json(force=True) or {}
        mem = load_mem()
        for k in ("user_name","wake_phrase","style_notes","persona"):
            if k in body and isinstance(body[k], str):
                mem[k] = body[k]
        save_mem(mem)
        return jsonify({"ok": True, "memory": mem})
    return jsonify(load_mem())

@app.post("/stt")
def stt():
    try:
        if "audio" not in request.files:
            return jsonify({"error": "no_audio"}), 400
        
        f = request.files["audio"]
        if not f or f.filename == '':
            return jsonify({"error": "empty_file"}), 400
            
        # Ensure static directory exists
        os.makedirs("static", exist_ok=True)
        
        # Determine file extension based on MIME type
        content_type = f.content_type or ""
        if "ogg" in content_type:
            ext = "ogg"
        elif "webm" in content_type:
            ext = "webm"
        elif "wav" in content_type:
            ext = "wav"
        elif "mp3" in content_type:
            ext = "mp3"
        else:
            # Default to webm for unknown types, but this might fail
            ext = "webm"
            
        tmp = os.path.join("static", f"hf_{int(time.time()*1000)}.{ext}")
        f.save(tmp)
        
        # Check if file was saved and has content
        if not os.path.exists(tmp) or os.path.getsize(tmp) == 0:
            return jsonify({"error": "file_save_failed"}), 500
        
        try:
            # Check file size before attempting transcription
            file_size = os.path.getsize(tmp)
            if file_size == 0:
                return jsonify({"error": "empty_audio_file"}), 400
            
            # Use the file name with proper extension for OpenAI
            with open(tmp, "rb") as af:
                # Create a file-like object with the correct name
                af.name = f"audio.{ext}"
                tx = oai.audio.transcriptions.create(
                    model="whisper-1", 
                    file=af,
                    response_format="text"
                )
            text = (tx or "").strip()
            return jsonify({"text": text})
        except Exception as transcription_error:
            error_msg = str(transcription_error)
            print(f"Transcription error: {transcription_error}")
            print(f"File size: {os.path.getsize(tmp) if os.path.exists(tmp) else 'File not found'}")
            print(f"Content type: {content_type}")
            print(f"Extension used: {ext}")
            print(f"Full traceback: {traceback.format_exc()}")
            
            # Return more specific error messages
            if "Invalid file format" in error_msg:
                return jsonify({"error": "unsupported_audio_format"}), 400
            else:
                return jsonify({"error": f"transcription_failed: {error_msg}"}), 500
        finally:
            try: 
                os.remove(tmp)
            except Exception as cleanup_error:
                print(f"Cleanup error: {cleanup_error}")
                
    except Exception as e:
        print(f"STT endpoint error: {e}")
        print(f"Full traceback: {traceback.format_exc()}")
        return jsonify({"error": f"stt_error: {str(e)}"}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=3000, debug=True)
