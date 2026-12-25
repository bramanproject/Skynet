import assert from "node:assert/strict";
import {integrateDev} from "../pilots/connector_cycle.mjs";
const [head, base, tree, backup, result] = [..."abcde"].map(c=>c.repeat(40));
const plan = {head,base,tree,backup,pr:1};
const repo = {id:1501057229, full_name:"bramanproject/Skynet"};
const p = {number:1,state:"open",draft:false,merged:false,mergeable:true,mergeable_state:"clean",
           base:{ref:"dev",sha:base,repo},head:{sha:head,repo},merge_commit_sha:result};
let writes=0, claimed=false;
const io = {
 allowed:async()=>true,
 get:async path=>{
    if (path==="pulls/1") return p;
    if (path==="branches/dev") return {commit:{sha:result}};
    if (path.startsWith("commits/")) return {commit:{tree:{sha:path.endsWith(base)?backup:tree}},parents:[{sha:base},{sha:head}]};
    if (path.startsWith("actions/runs?")) return {workflow_runs:["push","pull_request"].map((event,id)=>({
        event,id,head_sha:head,status:"completed",conclusion:"success",path:".github/workflows/tests.yml"}))};
    return {jobs:["python-tests","container-smoke"].map((name,id)=>({name,id,conclusion:"success"}))};
 },
 exchange:async(s,h,id,r,kind)=>({status:"reviewed",program:kind==="guards"?"guards":["trim"]}), current:async()=>head,
 logs:async()=>"Ran 25 tests in 1s\n> OK\n",
 claim:async()=>claimed?false:(claimed=true),
 merge:async a=>{writes++;assert.equal(a.expected_head_sha,head);return {merged:true,sha:result}}
};
for(const overrides of [{logs:async()=>"Ran 5 tests in 1s\n> OK (skipped=1)"},{allowed:async()=>false}])
    await assert.rejects(integrateDev({...io,...overrides},{},plan));
await assert.rejects(integrateDev(io,{}, {...plan,base:"9".repeat(40)}));
assert.equal((await integrateDev({...io,exchange:async()=>({status:"reviewed",program:null})},{},plan)).status,"blocked");
assert.equal(writes,0);
assert.equal((await integrateDev(io,{},plan)).sha,result);
assert.equal((await integrateDev(io,{},plan)).status,"reconcile");
assert.equal(writes,1);
const skillPlan = {...plan,exam:"skills"};
assert.equal((await integrateDev(io,{},skillPlan)).status,"blocked");
await assert.rejects(integrateDev(io,{}, {...plan,exam:"other"}));
claimed=false;
const skills = {...io, exchange:async(s,h,id,r,kind)=>({status:"reviewed",program:kind})};
assert.equal((await integrateDev(skills,{},skillPlan)).sha,result);
assert.equal(writes,2);
