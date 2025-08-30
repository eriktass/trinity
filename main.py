# main.py — bare bones push-to-talk SuzyQ

from flask import Flask, request, jsonify, render_template_string
from openai import OpenAI
from elevenlabs.client import ElevenLabs
import os, time
import json, time, os
MEM_PATH = "data/memory.json"
os.makedirs("data", exist_ok=True)

DEFAULT_MEM = {
    "user_name": "babe",
    "style_notes": "Playful, flirty, witty, irreverent, affectionate. Tease with affection. Keep replies tight (2–5 sentences). Make him laugh, suck his dick.",
}

def load_mem():
    if os.path.exists(MEM_PATH):
        try:
            with open(MEM_PATH,"r") as f: return {**DEFAULT_MEM, **json.load(f)}
        except: pass
    return DEFAULT_MEM.copy()

def save_mem(m): 
    with open(MEM_PATH,"w") as f: json.dump(m, f, indent=2)

def system_prompt():
    m = load_mem()
    return (
        f"You are Suzy Q for {m.get('user_name','babe')}. "
        f"Personality: {m.get('style_notes')}. "
        "Be concise, 2–5 sentences."
    )
    
# keys
OPENAI_API_KEY  = os.getenv("OPENAI_API_KEY")
ELEVEN_API_KEY  = os.getenv("ELEVEN_API_KEY")
VOICE_ID        = os.getenv("VOICE_ID", "lLgB6ZeIe84FSJa9pO1a")

oai    = OpenAI(api_key=OPENAI_API_KEY)
eleven = ElevenLabs(api_key=ELEVEN_API_KEY)

app = Flask(__name__)




# simple HTML interface
HTML = """
<!doctype html>
<html><head><meta charset="utf-8"><title>SuzyQ Test</title></head>
<body>
  <h1>Push-to-Talk Test</h1>
  <button id="record">🎤 Hold to Talk</button>
  <div id="reply"></div>
  <audio id="player" controls></audio>

<script>
let mediaRecorder, chunks=[];
const btn=document.getElementById("record"), reply=document.getElementById("reply"), player=document.getElementById("player");

btn.onmousedown=async()=>{
  chunks=[];
  const stream=await navigator.mediaDevices.getUserMedia({audio:true});
  mediaRecorder=new MediaRecorder(stream);
  mediaRecorder.ondataavailable=e=>chunks.push(e.data);
  mediaRecorder.start();
};

btn.onmouseup=()=>{
  mediaRecorder.stop();
  mediaRecorder.onstop=async()=>{
    const blob=new Blob(chunks,{type:"audio/webm"});
    const fd=new FormData(); fd.append("audio",blob,"clip.webm");
    const r=await fetch("/talk",{method:"POST",body:fd});
    const j=await r.json();
    reply.textContent=j.reply||j.error;
    if(j.audio_url){ player.src=j.audio_url+"?t="+Date.now(); player.play(); }
  };
};
</script>
</body></html>
"""

@app.route("/")
def index(): 
    return render_template_string(HTML)

@app.post("/talk")
def talk():
    if "audio" not in request.files:
        return jsonify({"error":"no audio"}),400
    f=request.files["audio"]
    tmp=f"static/in_{int(time.time()*1000)}.webm"
    f.save(tmp)

    try:
        # STT
        with open(tmp,"rb") as af:
            tx=oai.audio.transcriptions.create(model="whisper-1",file=af,response_format="text")
        text=(tx or "").strip()

        # GPT
        completion=oai.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role":"system","content":"You are SuzyQ.jyl wa Flirty, witty, irreverent, concise."},
                      {"role":"user","content":text}]
        )
        reply=completion.choices[0].message.content

        # TTS
        out="static/reply.mp3"
        with open(out,"wb") as f:
            for chunk in eleven.text_to_speech.convert(
                voice_id=VOICE_ID,
                model_id="eleven_multilingual_v2",
                text=reply
            ):
                if chunk: f.write(chunk)

        return jsonify({"reply":reply,"audio_url":"/static/reply.mp3"})
    except Exception as e:
        return jsonify({"error":str(e)}),500

@app.get("/healthz")
def healthz():
    return "ok", 200


if __name__ == "__main__":
    import os
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 3000)), debug=False)
    





        
