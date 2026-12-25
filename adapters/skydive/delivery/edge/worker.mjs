import { DurableObject } from "cloudflare:workers"

// Retain the existing Durable Object class for deployment compatibility.
export class Route extends DurableObject {}

const host="skydive.northstar-bench.workers.dev"

function status(code,message) {
  return new Response(message,{status:code,headers:{"Cache-Control":"no-store"}})
}

export default {
  async fetch(request,env) {
    const url=new URL(request.url)
    if(url.protocol!=="https:") return status(403,"HTTPS required")
    if(url.host!==host || url.pathname==="/_gateway") return status(404,"Not found")
    if(!["GET","POST"].includes(request.method)) return status(405,"Method not allowed")
    const headers=new Headers(request.headers)
    headers.delete("X-Skydive-Registration")
    headers.delete("X-Skydive-Origin")
    headers.delete("Host")
    const from=headers.get("Origin")
    if((request.method==="POST" || headers.has("Upgrade") || from) && from!==url.origin)
      return status(403,"Wrong origin")
    headers.set("X-Forwarded-Proto","https")
    const offline=()=>status(503,"Skydive is offline. Reconnect the bench portal and reload.")
    let body
    if(request.method==="POST") {
      const size=Number(headers.get("Content-Length"))
      if(!Number.isInteger(size)||size<1||size>2048) return status(400,"Invalid size")
      body=await request.arrayBuffer()
      if(body.byteLength!==size) return status(400,"Wrong size")
    }
    let response
    try {
      response=await env.BENCH.fetch("http://"+host+url.pathname+url.search,
        {method:request.method,headers,body,redirect:"manual"})
    } catch {return offline()}
    if(response.status===101) return response
    if(response.status>=500) return offline()
    const result=new Response(response.body,response)
    result.headers.set("Cache-Control","no-store")
    return result
  }
}
