// Run the real handler against SQLite with an in-memory D1 API shim. No external requests.
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {DatabaseSync} from 'node:sqlite'
import {readFileSync} from 'node:fs'
import {randomBytes,createHash} from 'node:crypto'
import assert from 'node:assert/strict'
import worker from './worker.mjs'
const sqlite=new DatabaseSync(':memory:')
sqlite.exec(`CREATE TABLE licenses(hash TEXT PRIMARY KEY, hwid TEXT, revoked INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)`)
for(let i=0;i<2;i++) sqlite.exec(readFileSync(new URL('./schema.sql',import.meta.url),'utf-8'))
const DB={
  prepare(sql) {
    const query=sqlite.prepare(sql)
    let args=[]
    return {
      bind(...params){args=params;return this},
      run(){return {meta:query.run(...args)}},
      first(){return query.get(...args)},
      all(){return {results:query.all(...args)}}
    }
  },
  batch(commands){
    sqlite.exec('BEGIN IMMEDIATE')
    try{
      const result=commands.map(stmt=>stmt.run())
      sqlite.exec('COMMIT')
      return result
    }catch(e){sqlite.exec('ROLLBACK');throw e}
  }
}
const realClock=Date.now
let time=2000000000
Date.now=()=>time*1000
const random=()=>randomBytes(32).toString('hex')
const relayToken=random()
const hwid=random()
let allowed=true
const env={DB,ADMIN_TOKEN:random(),RELAY_TOKENS:JSON.stringify({la:relayToken}),
  LIMIT:{limit:()=>({success:allowed})}}
const local='https://unit.invalid/route/'
async function call(action,body={},token='',status=200) {
  const response=await worker.fetch(new Request(local+action,{
    method:'POST',body:JSON.stringify(body),headers:{Authorization:'Bearer '+token}
  }),env)
  const data=await response.json()
  assert.equal(response.headers.get('cache-control'),'no-store')
  assert.equal(response.status,status,action+' '+(data.error||'unexpected success'))
  return data
}
const admin=(body,status=200)=>call('admin',body,env.ADMIN_TOKEN,status)
const grants=async (users=[]) => (await call('grants',{relay:'la',users},relayToken)).grants
const activate=(key,status=200)=>call('activate',{key,hwid},'',status)
assert.equal((await call('admin',{},relayToken,403)).error,'unauthorized')
await call('grants',{relay:'ny',users:[]},relayToken,403)
await call('grants',{relay:'la',users:[{user:random(),bytes:-1,active:1}]},relayToken,400)
await call('activate',{hwid,key:'x'.repeat(3000)},'',413)
await call('activate',{hwid,key:'x'},'',403)
await admin({op:'generate',product:'route',days:-1},400)
await admin({op:'generate',product:'route',limit:25},400)
allowed=false
await call('activate',{},'',429)
allowed=true

const basic=await admin({op:'generate',product:'mk'})
assert.equal((await activate(basic.key,403)).error,'entitlement')
assert.equal(sqlite.prepare('SELECT hwid FROM licenses').get().hwid,null)
await admin({op:'assign',id:basic.id,product:'bundle',category:'promo',days:2})
await admin({op:'assign',id:basic.id,product:'bundle'},409)
assert.equal((await admin({op:'list'})).licenses[0].category,'promo')
const shared=await activate(basic.key)
assert.equal(sqlite.prepare('SELECT hwid FROM licenses').get().hwid,hwid)
assert.equal((await call('activate',{key:basic.key,hwid:random()},'',403)).error,'used')
assert.equal((await grants()).length,1)
sqlite.prepare('UPDATE licenses SET revoked=1 WHERE hash=?').run(basic.id)
assert.deepEqual(await grants(),[])
assert.equal((await call('renew',{session:shared.session,hwid},'',403)).error,'revoked')

const route=await admin({op:'generate',product:'route',days:1,category:'beta',limit:2})
assert.match(route.key,/^MK(-[A-Z0-9]{4}){4}$/)
assert.equal(sqlite.prepare('SELECT count(*) n FROM licenses').get().n,1)
const auth=await activate(route.key)
assert.equal(auth.expires,time+300)
const renew=(session,status=200)=>call('renew',{session,hwid},'',status)
const [user]=await grants()
assert.equal(user.hash,createHash('sha256').update(Buffer.from(auth.ticket,'hex')).digest('hex'))
assert.equal(user.limit,2)
assert.notEqual(user.user,route.id)
const saved=JSON.stringify(sqlite.prepare('SELECT * FROM route_sessions').all())
for (const secret of [auth.session,auth.ticket,route.key])assert(!saved.includes(secret))
time+=150
const renewal=await renew(auth.session)
assert.equal(renewal.ticket,auth.ticket)
assert.equal(renewal.expires,time+300)
time+=301
assert.deepEqual(await grants(),[])
const resumed=await renew(auth.session)
assert.notEqual(resumed.ticket,auth.ticket)
await admin({op:'limit',id:route.id,limit:6})
assert.equal((await grants([{user:user.user,active:3,bytes:4096}]))[0].limit,6)
const dashboard=await admin({op:'dashboard'})
assert.equal(dashboard.relays[0].users[0].bytes,4096)
assert(dashboard.failures.length>0)
assert(!JSON.stringify(dashboard).includes(hwid))
await call('renew',{session:auth.session,hwid:random()},'',403)
await call('logout',{session:auth.session,hwid})
await renew(auth.session,403)
assert.deepEqual(await grants(),[])
const replaced=await activate(route.key)
await activate(route.key)
await renew(replaced.session,403)
await admin({op:'reset',id:route.id})
assert.deepEqual(await grants(),[])
const last=await activate(route.key)
time+=86400
assert.equal((await renew(last.session,403)).error,'expired')
assert.equal((await activate(route.key,403)).error,'expired')
assert.deepEqual(await grants(),[])
const bundled=await admin({op:'generate',product:'bundle'})
const online=await activate(bundled.key)
await admin({op:'revoke',id:bundled.id})
assert.equal((await renew(online.session,403)).error,'revoked')
assert.deepEqual(await grants(),[])
assert.equal(sqlite.prepare('SELECT revoked FROM licenses WHERE hash=?').get(bundled.id).revoked,0)
time+=31*86400
await worker.scheduled({},env)
for (const table of ['route_sessions','route_telemetry','route_failures']) {
  assert.equal(sqlite.prepare('SELECT count(*) n FROM '+table).get().n,0)
}
// At the grant inventory bound, new activations must never evict live users.
const cohort=[]
for(let i=0;i<256;i++){
  const entry=await admin({op:'generate',product:'route'})
  cohort.push(await activate(entry.key))
}
assert.equal((await grants()).length,256)
const extra=await admin({op:'generate',product:'route'})
assert.equal((await activate(extra.key,403)).error,'limited')
assert.equal(sqlite.prepare('SELECT hwid FROM route_entitlements WHERE id=?').get(extra.id).hwid,null)
await renew(cohort[0].session)
await call('logout',{session:cohort[1].session,hwid})
await activate(extra.key)
assert.equal((await grants()).length,256)
time+=31*86400
await worker.scheduled({},env)
assert.deepEqual(await grants(),[])
Date.now=realClock
if(process.env.MK_FLOW_TEST==='1'){
  const code=await admin({op:'generate',product:'route',limit:1,category:'beta'})
  const {ticket}=await activate(code.key)
  const snapshot=()=>call('grants',{relay:'la',users:[]},relayToken)
  const active=await snapshot()
  assert.equal(active.grants.length,1)
  assert.equal(active.grants[0].limit,1)
  await admin({op:'revoke',id:code.id})
  const revoked=await snapshot()
  assert.deepEqual(revoked.grants,[])
  const child=spawnSync('python3',[fileURLToPath(new URL('./flow_test.py',import.meta.url))],
    {input:JSON.stringify({ticket,active,revoked}),stdio:['pipe','inherit','inherit'],timeout:90000})
  if(child.error)throw child.error
  assert.equal(child.status,0,'Worker-to-relay pipeline failed')
}
sqlite.close()
console.log('Worker SQLite integration passed. MK-only isolation, bundles, HWID, grant hashes, refresh, expiry, logout, admin, counters, limits, revocation and cleanup.')
