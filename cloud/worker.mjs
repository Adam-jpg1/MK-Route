// Isolated /route/* Worker. Bind the existing MK Tweaks D1 database only after review.
const bytes = x => new TextEncoder().encode(x)
const hex = a => Array.from(new Uint8Array(a), b => b.toString(16).padStart(2, '0')).join('')
const random = () => hex(crypto.getRandomValues(new Uint8Array(32)))
const sha = async data => hex(await crypto.subtle.digest('SHA-256', data))
const hash = text => sha(bytes(text))
const digest = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value)
const integer = (n, a, b) => Number.isSafeInteger(n) && n >= a && n <= b
const reply = (value, status=200) => Response.json(value, {status,headers:{'Cache-Control':'no-store'}})
const fail = (error='invalid',status=403) => reply({error},status)
const now = () => Math.floor(Date.now()/1000)
const genKey = () => {
  const alphabet='ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
  const chars = Array.from(crypto.getRandomValues(new Uint8Array(16)), b=>alphabet[b&31]).join('')
  return 'MK-'+chars.match(/.{4}/g).join('-')
}
async function bearer(req, token) {
  const auth = req.headers.get('Authorization')
  if (typeof token!=='string'||!/^\S{32,1024}$/.test(token)||!auth||auth.length>1031) return false
  // A random HMAC key per request prevents timing comparisons on the actual secret.
  const key = await crypto.subtle.importKey('raw', crypto.getRandomValues(new Uint8Array(32)),
    {name:'HMAC',hash:'SHA-256'},false,['sign','verify'])
  const sig=await crypto.subtle.sign('HMAC',key,bytes('Bearer '+token))
  return crypto.subtle.verify('HMAC',key,sig,bytes(auth))
}
async function admin(env,db,body,t) {
  const {id,op,product,days=0,limit=4,category='customer',offset=0}=body
  if(op==='list' && integer(offset,0,10000000)) {
    const rows=await db(`SELECT id,subject AS user,product,category,expires,revoked,
      hwid IS NOT NULL AS bound,max_flows AS "limit" FROM route_access
      UNION ALL SELECT hash,NULL,'mk','customer',NULL,revoked,hwid IS NOT NULL,NULL
      FROM licenses WHERE hash NOT IN (SELECT id FROM route_entitlements)
      ORDER BY id LIMIT 100 OFFSET ?`,offset).all()
    return reply({licenses:rows.results})
  }
  if(op==='dashboard'){
    const relays=(await db('SELECT * FROM route_telemetry ORDER BY relay LIMIT 32').all()).results
    const failures=(await db('SELECT * FROM route_failures WHERE minute>=? ORDER BY minute DESC LIMIT 200',t-86400).all()).results
    return reply({relays:relays.map(r=>({relay:r.relay,updated:r.updated,users:JSON.parse(r.counters)})),failures})
  }
  if(op==='generate'||op==='assign'){
    if(!['mk','route','bundle'].includes(product)||!integer(limit,1,24)||!integer(days,0,3650)
       ||!['customer','promo','beta'].includes(category)|| (product==='mk' && days!==0))return fail('invalid',400)
    const create=op==='generate'
    const key=create?genKey():null
    const code=create?await hash(key):id
    if(!digest(code)||(!create && product!=='bundle'))return fail('invalid',400)
    const expiry=days?t+days*86400:null
    const writes=[]
    if(create&&product!=='route')writes.push(db('INSERT INTO licenses(hash) VALUES (?)',code))
    if(product!=='mk'){
      writes.push(db(`INSERT OR IGNORE INTO route_entitlements(id,subject,product,category,expires,max_flows)
        SELECT ?,?,?,?,?,? WHERE ?='route' OR EXISTS(SELECT 1 FROM licenses WHERE hash=? AND revoked=0)`,
        code,random(),product,category,expiry,limit,product,code))
    }
    const result=await env.DB.batch(writes)
    if(result.some(r=>r.meta.changes!==1))return fail('invalid',409)
    return reply(create?{id:code,key}:{ok:true})
  }
  if(!digest(id))return fail('invalid',400)
  if(op==='limit'&&integer(body.limit,1,24)){
    const result=await db('UPDATE route_entitlements SET max_flows=? WHERE id=?',limit,id).run()
    return result.meta.changes?reply({ok:true}):fail('invalid',404)
  }
  if(op==='revoke'||op==='reset'){
    const change=op==='revoke'?'revoked=1':'hwid=NULL'
    const [result]=await env.DB.batch([
      db('UPDATE route_entitlements SET '+change+' WHERE id=?',id),
      db(op==='reset'?'DELETE FROM route_sessions WHERE id=?':'UPDATE route_sessions SET deadline=0 WHERE id=?',id)])
    return result.meta.changes?reply({ok:true}):fail('invalid',404)
  }
  return fail('invalid',400)
}
async function grants(req,env,db,{relay,users},t){
  if(typeof relay!=='string'||!/^[A-Za-z0-9_-]{1,64}$/.test(relay))return fail()
  const tokens=JSON.parse(env.RELAY_TOKENS||'{}')
  if(!Object.hasOwn(tokens,relay)||!(await bearer(req,tokens[relay])))return fail('unauthorized')
  if(!Array.isArray(users)||users.length>256)return fail('invalid',400)
  const seen=new Set()
  for(const r of users){
    if(!r||Object.keys(r).length!==3||!digest(r.user)||seen.has(r.user)||
       !integer(r.active,0,32)||!integer(r.bytes,0,Number.MAX_SAFE_INTEGER))return fail('invalid',400)
    seen.add(r.user)
  }
  await db(`INSERT INTO route_telemetry VALUES (?,?,?) ON CONFLICT(relay) DO UPDATE SET
    updated=excluded.updated,counters=excluded.counters WHERE excluded.updated>=updated`,
    relay,t,JSON.stringify(users)).run()
  const rows=await db(`SELECT a.subject AS user,s.ticket AS hash,s.deadline AS expires,a.max_flows AS "limit"
    FROM route_sessions s JOIN route_access a ON a.id=s.id AND a.hwid=s.hwid
    WHERE a.revoked=0 AND s.deadline>? AND s.until_time>=s.deadline
    AND (a.expires IS NULL OR a.expires>=s.deadline) ORDER BY a.subject LIMIT 257`,t+5).all()
  if(rows.results.length>256)return fail('capacity',503)
  return reply({generated:t,grants:rows.results})
}
async function access(path,env,db,{key,session,hwid},t){
  const reject=async error=>{
    await db(`INSERT INTO route_failures VALUES (?,?,1)
      ON CONFLICT(minute,error) DO UPDATE SET total=total+1`,t-t%60,error).run()
    return fail(error)
  }
  if(!digest(hwid))return reject('invalid')
  const activating=path==='/route/activate'
  let id, previous
  if(activating){
    if(typeof key!=='string'||!/^MK(-[A-Z0-9]{4}){4}$/.test(key))return reject('invalid')
    id=await hash(key)
    session=random()
  }else{
    if(!digest(session))return reject('invalid')
    previous=await db('SELECT * FROM route_sessions WHERE digest=? AND hwid=?',await hash(session),hwid).first()
    if(!previous)return reject('invalid')
    id=previous.id
    if(path==='/route/logout'){
      await db('DELETE FROM route_sessions WHERE digest=?',previous.digest).run()
      return reply({ok:true})
    }
    if(previous.until_time<=t)return reject('expired')
  }
  const row=await db('SELECT * FROM route_access WHERE id=?',id).first()
  if(!row)return reject((await db('SELECT 1 FROM licenses WHERE hash=?',id).first())?'entitlement':'invalid')
  if(row.revoked)return reject('revoked')
  if(row.expires!==null&&row.expires<=t)return reject('expired')
  if(row.hwid!==hwid && (row.hwid!==null||!activating))return reject('used')
  const until=previous?.until_time??Math.min(t+30*86400,row.expires??Infinity)
  const expires=Math.min(t+300,until)
  const nonce=previous?.deadline>t ? previous.nonce : random()
  // Only digests are persisted. Derive the same 32-byte bearer during live renewal.
  const raw=await crypto.subtle.digest('SHA-256',bytes('MK-Route-v1:'+session+':'+nonce))
  const ticket=hex(raw),ticketHash=await sha(raw)
  const writes=[]
  if(activating){
    if(row.product==='bundle'){
      writes.push(db(`UPDATE licenses SET hwid=? WHERE hash=? AND revoked=0 AND hwid IS NULL
        AND EXISTS (SELECT 1 FROM route_entitlements WHERE id=? AND revoked=0 AND product='bundle')
        AND (SELECT count(*) FROM route_sessions WHERE deadline>? AND id<>?)<256`,hwid,id,id,t,id))
    }else{
      writes.push(db(`UPDATE route_entitlements SET hwid=? WHERE id=? AND product='route' AND revoked=0 AND hwid IS NULL
        AND (SELECT count(*) FROM route_sessions WHERE deadline>? AND id<>?)<256`,hwid,id,t,id))
    }
  }
  // Admission and replacement are serialized in D1. A renewal cannot resurrect a signed-out session.
  writes.push(db(`INSERT OR REPLACE INTO route_sessions(id,digest,hwid,until_time,nonce,ticket,deadline)
    SELECT id,?,?,?,?,?,? FROM route_access WHERE id=? AND hwid=? AND revoked=0
    AND (expires IS NULL OR expires>=?) AND (?=1 OR EXISTS(
      SELECT 1 FROM route_sessions WHERE id=? AND digest=? AND nonce=?))
    AND (SELECT count(*) FROM route_sessions WHERE deadline>? AND id<>?)<256`,
    await hash(session),hwid,until,nonce,ticketHash,expires,id,hwid,expires,
    +activating,id,previous?.digest??'',previous?.nonce??'',t,id))
  const results=await env.DB.batch(writes)
  if(results.at(-1).meta.changes<1)return reject('limited')
  return reply({session,ticket,expires})
}
async function handle(req,env){
  const {pathname:path,protocol,search}=new URL(req.url)
  if(protocol!=='https:'||search||req.method!=='POST')return fail('invalid',400)
  const t=now()
  const db=(query,...args)=>args.length?env.DB.prepare(query).bind(...args):env.DB.prepare(query)
  const relay=path==='/route/grants'
  const ip=req.headers.get('CF-Connecting-IP')||'local'
  if(!(await env.LIMIT.limit({key:(relay?'relay:':'access:')+ip})).success)return fail('limited',429)
  if(path==='/route/admin'&&!(await bearer(req,env.ADMIN_TOKEN)))return fail('unauthorized')
  const max=relay?65536:2048
  if(Number(req.headers.get('Content-Length'))>max || !req.body)return fail('invalid',413)
  const reader=req.body.getReader()
  const buffer=new Uint8Array(max)
  let length=0
  while(true){
    const {done,value}=await reader.read()
    if(done)break
    if(value.length>max-length){await reader.cancel();return fail('invalid',413)}
    buffer.set(value,length);length+=value.length
  }
  const body=JSON.parse(new TextDecoder().decode(buffer.subarray(0,length)))
  if(!body||Array.isArray(body)||typeof body!=='object')return fail('invalid',400)
  if(path==='/route/admin')return admin(env,db,body,t)
  if(relay)return grants(req,env,db,body,t)
  if(!['/route/activate','/route/renew','/route/logout'].includes(path))return fail('invalid',404)
  return access(path,env,db,body,t)
}
export default {
  async fetch(req,env){
    try{return await handle(req,env)}
    catch(e){return e instanceof SyntaxError?fail('invalid',400):fail('server',503)}
  },
  async scheduled(_event,env){
    const t=now()
    await env.DB.batch([
      env.DB.prepare('DELETE FROM route_failures WHERE minute<?').bind(t-86400),
      env.DB.prepare('DELETE FROM route_telemetry WHERE updated<?').bind(t-86400),
      env.DB.prepare('DELETE FROM route_sessions WHERE until_time<=?').bind(t)])
  }
}
