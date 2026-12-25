import { DurableObject } from "cloudflare:workers"

// Only the installed Mac can renew the authenticated gateway address.
// Keep camera frames and pilot traffic out of durable storage.
export class Route extends DurableObject {
  async renew(origin) {
    await this.ctx.storage.put("lease", {origin, until:Date.now()+180000})
  }
  async current() {
    const lease=await this.ctx.storage.get("lease")
    return lease?.until > Date.now() ? lease.origin : null
  }
}

function status(code,message) {
  return new Response(message,{status:code,headers:{"Cache-Control":"no-store"}})
}

export default {
  async fetch(request,env) {
    const url=new URL(request.url)
    if(url.protocol!=="https:") return status(403,"HTTPS required")
    const route=env.ROUTES.get(env.ROUTES.idFromName("skydive"))
    if(url.pathname==="/_gateway") {
      const key=request.headers.get("X-Skydive-Registration")
      const enc=new TextEncoder()
      if(request.method!=="POST" || !env.REGISTRATION || !key ||
         enc.encode(key).length!==enc.encode(env.REGISTRATION).length ||
         !crypto.subtle.timingSafeEqual(enc.encode(key),enc.encode(env.REGISTRATION)))
        return status(403,"Forbidden")
      const origin=request.headers.get("X-Skydive-Origin")
      if(!/^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/.test(origin)) return status(400,"Invalid gateway")
      await route.renew(origin)
      return status(200,"Registered")
    }
    if(!["GET","POST"].includes(request.method)) return status(405,"Method not allowed")
    const headers=new Headers(request.headers)
    headers.delete("X-Skydive-Registration")
    headers.delete("X-Skydive-Origin")
    headers.delete("Host")
    const from=headers.get("Origin")
    if((request.method==="POST" || headers.has("Upgrade") || from) && from!==url.origin)
      return status(403,"Wrong origin")
    const origin=await route.current()
    const offline=()=>status(503,"Skydive is offline. Reconnect the bench portal and reload.")
    if(!origin) return offline()
    if(from) headers.set("Origin",origin)
    let body
    if(request.method==="POST") {
      const size=Number(headers.get("Content-Length"))
      if(!Number.isInteger(size)||size<1||size>2048) return status(400,"Invalid size")
      body=await request.arrayBuffer()
      if(body.byteLength!==size) return status(400,"Wrong size")
    }
    let response
    try {
      response=await fetch(origin+url.pathname+url.search,
        {method:request.method,headers,body,redirect:"manual",cache:"no-store"})
    } catch {return offline()}
    if(response.status===101) return response
    if(response.status>=500) return offline()
    const result=new Response(response.body,response)
    const csp=result.headers.get("Content-Security-Policy")
    if(csp) result.headers.set("Content-Security-Policy",csp.replace("wss://"+new URL(origin).host,"wss://"+url.host))
    result.headers.set("Cache-Control","no-store")
    return result
  }
}
