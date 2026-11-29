"""HTTP interface (FastAPI).

    uvicorn app.interfaces.api:app --port 8000

POST /chat {"session_id": "...", "message": "..."}  -> assistant reply + dialogue state
GET  /session/{id}                                 -> stored state and history
POST /reset/{id}                                   -> forget a session
GET  /                                             -> minimal browser chat page
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app.dialogue.manager import DialogueManager

app = FastAPI(title="Specialist Referral Scheduling Assistant", version="1.0.0")
_manager: Optional[DialogueManager] = None
_SESSION_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")


def manager() -> DialogueManager:
    global _manager
    if _manager is None:          # built lazily so importing the module stays cheap
        _manager = DialogueManager()
    return _manager


class ChatRequest(BaseModel):
    session_id: str = Field(..., description="Client-chosen conversation id (letters, digits, - or _)")
    message: str = Field(..., max_length=2000)


class ChatResponse(BaseModel):
    reply: str
    stage: str
    slots: Dict[str, object]
    intent: str
    confidence: float
    entities: Dict[str, object]
    trace: List[str]
    booking_id: Optional[str] = None


def _check_session(session_id: str) -> None:
    if not _SESSION_RE.match(session_id):
        raise HTTPException(status_code=422, detail="session_id must match [A-Za-z0-9_-]{1,64}")


@app.get("/health")
def health() -> dict:
    dm = manager()
    return {"status": "ok", "intents": len(dm.classifier.labels_), "today": dm.clock().isoformat()}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    _check_session(req.session_id)
    r = manager().handle(req.session_id, req.message)
    return ChatResponse(reply=r.text, stage=r.stage, slots=r.slots, intent=r.intent, confidence=r.confidence,
                        entities=r.entities, trace=r.trace, booking_id=r.booking_id)


@app.get("/session/{session_id}")
def session(session_id: str) -> dict:
    _check_session(session_id)
    state = manager().store.load(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="unknown session")
    return state.to_dict()


@app.post("/reset/{session_id}")
def reset(session_id: str) -> dict:
    _check_session(session_id)
    manager().reset(session_id)
    return {"status": "reset", "session_id": session_id}


_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Referral Scheduling Assistant</title>
<style>
body{font-family:system-ui,sans-serif;max-width:760px;margin:24px auto;padding:0 12px;color:#1c2733}
#log{border:1px solid #c9d3dd;border-radius:8px;height:60vh;overflow:auto;padding:12px;background:#f7f9fb}
.m{margin:8px 0;white-space:pre-wrap;line-height:1.4}.u{text-align:right;color:#0b4f8a}
.d{font:12px ui-monospace,monospace;color:#6a7682}
form{display:flex;gap:8px;margin-top:10px}input{flex:1;padding:10px;border:1px solid #c9d3dd;border-radius:6px}
button{padding:10px 16px;border:0;border-radius:6px;background:#0b4f8a;color:#fff;cursor:pointer}
</style></head><body>
<h2>Specialist Referral Scheduling Assistant</h2>
<p class="d">Synthetic data only. Session <span id="sid"></span> &middot; <label><input type="checkbox" id="dbg" checked> show NLU / policy trace</label></p>
<div id="log"></div>
<form id="f"><input id="t" autocomplete="off" placeholder="Type a message, e.g. I need to book with REF-2026-0001" autofocus><button>Send</button></form>
<script>
const sid='web-'+Math.random().toString(36).slice(2,10);document.getElementById('sid').textContent=sid;
const log=document.getElementById('log');
function add(text,cls){const d=document.createElement('div');d.className='m '+cls;d.textContent=text;log.appendChild(d);log.scrollTop=log.scrollHeight;}
document.getElementById('f').addEventListener('submit',async e=>{e.preventDefault();const t=document.getElementById('t');const msg=t.value;t.value='';
 add(msg,'u');
 try{const r=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({session_id:sid,message:msg})});
  const j=await r.json();
  if(!r.ok){add('Error: '+JSON.stringify(j.detail),'d');return;}
  if(document.getElementById('dbg').checked)add('intent='+j.intent+' ('+j.confidence+') entities='+JSON.stringify(j.entities)+'\\n'+j.trace.join(' > ')+' | stage='+j.stage,'d');
  add(j.reply,'a');}catch(err){add('Network error: '+err,'d');}
});
</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return _PAGE
