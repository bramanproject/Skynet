// Run from a trusted installation. The host binds only these scoped operations.
export async function reviewCycle(io, environment, sha, kind = 'text') {
    const resolve = async receipt => io.exchange(sha, await io.current(), environment.automationId, receipt, kind);
    const initial = await resolve(null);
    if (initial.status !== "pending") return initial;
    if (await io.current() !== sha) throw Error("Revision moved");
    const {data, dedupeKey} = initial.request;
    if (dedupeKey !== "skynet-" + kind + "-v1-" + sha) throw Error("Bad key");
    const {run: job} = await io.run({...environment, data, dedupeKey});
    const runId = job.id;
    for (let attempt = 0; attempt < 24; attempt++) {
        const {run} = await io.read({...environment, runId});
        if (run.status === "COMPLETED") {
            const task = await io.check({cloudAgentId: run.cloudAgentId,
                sessionId: run.sessionId, taskId:run.cloudAgentTaskId});
            const pick = (obj, keys) => Object.fromEntries(keys.split(" ").map(k=>[k,obj[k]]));
            return resolve({runId,
                run:{...pick(run,"id automationId status cloudAgentTaskId cloudAgentId sessionId error resultText"),
                     snapshot:pick(run.snapshot,"railwayAccess data")},
                task:pick(task,"status taskId cloudAgentId sessionId metadata model error text")});
        }
        if (!["PENDING","RUNNING"].includes(run.status)) throw Error("Review stopped");
        await io.wait(2500);
    }
    return {status:"pending",runId};
}

export async function integrateDev(io, environment, approval) {
    // A trusted runner supplies a per-tree plan from outside the checkout.
    const {pr, base, head, tree, backup} = approval;
    const hash = x => typeof x === "string" && /^[0-9a-f]{40}$/.test(x);
    if (![base, head, tree, backup].every(hash) || base === head ||
        !Number.isSafeInteger(pr) || pr < 1) throw Error("Invalid plan");
    const check = async () => {
        if (!await io.allowed(approval)) throw Error("Not enabled");
        const p = await io.get("pulls/" + pr);
        if (p.number !== pr || p.state !== "open" || p.draft !== false || p.merged !== false ||
            p.mergeable !== true || p.mergeable_state !== "clean" || p.base.ref !== "dev" ||
            p.base.sha !== base || p.head.sha !== head ||
            ![p.head,p.base].every(x => x.repo.id === 1501057229 && x.repo.full_name === "bramanproject/Skynet"))
            throw Error("PR moved or not clean");
        const merge = await io.get("commits/" + p.merge_commit_sha);
        if (merge.commit.tree.sha !== tree || merge.parents.length !== 2 ||
            merge.parents[0].sha !== base || merge.parents[1].sha !== head ||
            (await io.get("commits/" + base)).commit.tree.sha !== backup ||
            (await io.get("commits/" + head)).commit.tree.sha !== tree)
            throw Error("Tree mismatch");
        const runs = (await io.get("actions/runs?head_sha=" + head)).workflow_runs;
        const ids = [];
        for (const event of ["push","pull_request"]) {
            const run = runs.filter(x=>x.event === event && x.head_sha === head &&
                x.path === ".github/workflows/tests.yml").sort((a,b)=>b.id-a.id)[0];
            if (!run || run.conclusion !== "success" || run.status !== "completed")
                throw Error("Missing clean run");
            const jobs = (await io.get("actions/runs/" + run.id + "/jobs")).jobs;
            if (jobs.length !== 2 || !jobs.every(x=>x.conclusion==="success") ||
                !jobs.some(x=>x.name==="container-smoke")) throw Error("Incomplete tests");
            const unit = jobs.find(x=>x.name==="python-tests");
            const logs = await io.logs(unit.id);
            if (!/Ran [1-9][0-9]* tests in /.test(logs) || !/ OK\s*$/m.test(logs) ||
                /OK \(skipped|\.\.\. skipped|FAILED \(/.test(logs)) throw Error("Tests skipped or failed");
            ids.push(run.id, unit.id);
        }
        return ids.join("/");
    };
    const initial = await check();
    if (approval.exam === "skills") {
        const result = await reviewCycle(io, environment, head, "skills");
        if (result.status !== "reviewed" || result.program !== "skills") return {status:"blocked"};
    } else {
        if (approval.exam !== undefined) throw Error("Unexpected exercise");
        const verdict = await reviewCycle(io, environment, head);
        if (verdict.status !== "reviewed" || !Array.isArray(verdict.program) || !verdict.program.length)
            return {status:"blocked"};
        const guards = await reviewCycle(io, environment, head, "guards");
        if (guards.status !== "reviewed" || guards.program !== "guards") return {status:"blocked"};
    }
    if (initial !== await check() || !await io.claim(head)) return {status:"reconcile"};
    if (initial !== await check()) throw Error("Checks changed");
    const result = await io.merge({pr_number:pr,expected_head_sha:head,merge_method:"merge"});
    if (!result.merged || !hash(result.sha)) return {status:"reconcile"};
    const commit = await io.get("commits/" + result.sha);
    if (commit.commit.tree.sha !== tree || commit.parents.length !== 2 ||
        commit.parents[0].sha !== base || commit.parents[1].sha !== head ||
        (await io.get("branches/dev")).commit.sha !== result.sha) return {status:"reconcile"};
    return {status:"merged-await-ci",sha:result.sha};
}
