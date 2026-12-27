import { DurableObject } from "cloudflare:workers"

const headers = {"Cache-Control":"no-store", "X-Content-Type-Options":"nosniff",
  "Cross-Origin-Resource-Policy":"same-origin","Referrer-Policy":"no-referrer",
  "Content-Security-Policy":"default-src 'none'; img-src 'self' blob:; connect-src 'self'; script-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"}
const reply=(status,body=null,extra={})=>new Response(body,{status,headers:{...headers,...extra}})
const html = `<!doctype html><meta name="viewport" content="width=device-width">
<title>Astra · Northstar</title><style>body{background:#101924;color:white;font:16px system-ui;margin:2vw}
header{display:flex;justify-content:space-between;margin-bottom:1rem}span{color:#f6ca86}img{width:100%;max-height:88vh;object-fit:contain}</style>
<header><b>Northstar / Astra · View only</b><span>Connecting</span></header><img alt=""><script src="/watch.js"></script>`
const js = `const img=document.querySelector('img'), state=document.querySelector('span')
let prev, timer
function stale(){img.removeAttribute('src');state.textContent='No recent browser frame'}
async function poll(){
 try{
 const r=await fetch('/frame',{cache:'no-store',signal:AbortSignal.timeout(3500)})
 if(!r.ok)throw Error()
 const t=Number(r.headers.get('X-Captured'))
 const age=Number(r.headers.get('X-Age'))
 const data=await r.blob()
 if(age>6000)throw Error()
 if(prev)URL.revokeObjectURL(prev)
 img.src=prev=URL.createObjectURL(data)
 state.textContent='Browser capture · '+new Date(t).toLocaleTimeString()
 clearTimeout(timer);timer=setTimeout(stale,6500-age)
 }catch{stale()}
 setTimeout(poll,document.hidden?5000:1000)
}
poll()`

// Only the latest viewport exists in memory. No history or return channel.
export class Screen extends DurableObject {
  async fetch(req) {
    if(req.method==="PUT"){
      const stamp=Number(req.headers.get("X-Captured"))
      if(!Number.isSafeInteger(stamp)||Math.abs(Date.now()-stamp)>5000||stamp<=(this.stamp||0))return reply(409)
      const bytes=new Uint8Array(await req.arrayBuffer())
      if(bytes[0]!==255||bytes[1]!==216||bytes.length>600000)return reply(400)
      if(stamp<=(this.stamp||0))return reply(409)
      this.frame=bytes
      this.stamp=stamp
      return reply(204)
    }
    const age=Date.now()-this.stamp
    if(!this.frame||age>6000){this.frame=null;return reply(503)}
    return reply(200,this.frame,{"Content-Type":"image/jpeg","X-Captured":String(this.stamp),"X-Age":String(age)})
  }
}

export default {
  async fetch(req,env) {
    const u=new URL(req.url)
    if(u.protocol!=="https:"||u.hostname!=="skydive-watch.northstar-bench.workers.dev")return reply(403)
    const write=req.method==="PUT"&&u.pathname==="/frame"
    if(!write&&req.method!=="GET")return reply(405)
    const auth=req.headers.get("Authorization")||""
    const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(auth))
    const expected=write?env.WRITER:env.VIEWER
    if(!expected||!crypto.subtle.timingSafeEqual(digest,Uint8Array.from(atob(expected),c=>c.charCodeAt(0))))
      return reply(401,null,write?{}:{"WWW-Authenticate":'Basic realm="Northstar spectator"'})
    if(u.pathname==="/")return reply(200,html,{"Content-Type":"text/html; charset=utf-8"})
    if(u.pathname==="/watch.js")return reply(200,js,{"Content-Type":"text/javascript"})
    if(u.pathname!=="/frame")return reply(404)
    if(write&&!(Number(req.headers.get("Content-Length"))>0&&Number(req.headers.get("Content-Length"))<=600000))return reply(413)
    return env.SCREEN.getByName("astra").fetch(req)
  }
}
