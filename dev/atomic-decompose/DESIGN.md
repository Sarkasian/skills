# atomic-decompose: the idea

The owner's statement of 14 December 2026, set out as a brief. Sections 1 to 4 are the owner's idea and are the reference for every change to the skill. Section 5 is what follows from it for the build, section 6 holds what the owner has settled since, and section 7 the published work it was checked against. Where this file and `PARE-BACK.md` disagree, this file wins.

## 1. The problem

- An agent given a task goes away and does it. The larger the task, the more likely it is that the agent does not complete everything, and does not consider things it should have considered in solving the problem.
- This is worst for smaller models and still true of enterprise models: a breadth search of the idea space is often not performed.

## 2. The idea

Truly agentic behaviour: a skill that takes any task a user gives an agent and carries it through to a solution, however large the task is and however long it takes.

It does that as a framework for problem solving:

1. **Decompose.** The request is broken down into atomic tasks, using the Minto Pyramid and the MECE principle: one question at the top, parts that do not overlap and together cover everything, split until each task is atomic. Covering everything is the point: the breadth of the problem is laid out before the work starts, so that nothing that should be considered is left out.
2. **Atomic tasks of any kind.** A task can be "research into xyz" or "write a report on abc" as much as a change to code.
3. **A task's result can call for a reassessment.** Whatever a task returns may include that the plan needs to be looked at again, for example when research turns up something unexpected.
4. **The plan is continuously reassessed and reformed.** This goes on for as long as is necessary to solve the problem.
5. **Sources of information, the user among them.** The user is a source like any other. When the agent needs information, most likely a clarification, it may choose to ask the user a question. Otherwise it behaves agentically and carries on.
6. **Sub-agents at the same time.** The skill can run several sub-agents simultaneously to improve throughput.

## 3. A framework that combines with other skills

atomic-decompose is the process; another skill can supply the method for a kind of work.

Example: a deep research skill says what deep research needs, where to look and what to do with findings. atomic-decompose does the research itself: it breaks the research into tasks, runs them, reassesses the plan as findings come in, and carries on until the question is answered.

So the skill must be able to take another skill's guidance as an input to planning and to the tasks it hands out, and must not carry methods of its own for particular kinds of work.

## 4. Who it is for

- Smaller models, which lose the most on large tasks.
- Enterprise models too, which also skip the breadth search.
- Any agent in any harness.

## 5. What follows for the build

- **The plan lives on disk**, with each task's result beside it. A long run outlasts any one context, and several sub-agents need one shared place to read from and report to. A refreshed context reads the plan and carries on.
- **Every task returns two things:** its result, and whether the plan needs to be reassessed and why.
- **Reassessment is a normal step, not an exception.** After any task the plan may gain tasks, lose tasks or have tasks split.
- **A question to the user is a task like any other:** a source to consult. It is asked when the information is needed, at any point in the run, and the work that does not depend on it carries on.
- **Independent tasks can run at the same time**, each in its own sub-agent, where the host has sub-agents. Where it has none, the same plan runs one task at a time.
- **A task's brief can name a skill to follow**, and planning can start from a skill's guidance.
- **A task is finished when its result has been checked**, by a command for work that can be tested and against stated points for research and writing.
- **It stays a light scaffold.** The script keeps the plan, hands out tasks, takes results and says where things stand. The judgement is the agent's.

## 6. Settled by the owner (14 December)

- **A question nobody answers.** The task that needs the answer waits. Every task that does not depend on it carries on in the background for as long as there is work, and then the run waits for the user. Nothing is assumed on the user's behalf.
- **A crash loses nothing.** The saved state is enough to work out where the run was and carry on.
- **No budget by default.** The run goes on until the question is answered. The user may set a limit (time or tasks) as an option; without one there is none.

- **Depth: breadth first, then deeper one node at a time.** Each node belongs to a Minto tranche: it and its sister nodes come from one parent and together answer that parent, and this repeats at every level. The whole breadth of a level is laid out first. Each node is either atomic (do it) or to be split, and splitting it is itself a task, done when the results it depends on are in. Before work starts on a tranche, one pass asks only "what is missing from this split?".
- **Discrepancies: the node is the jury, the coordinator the judge.** The node gets a task and a response format. The brief states what the task assumes, and the format has a field that must be filled: what contradicted the brief or was not expected, or "none". The node reports facts; the coordinator reads every response against the plan and decides whether the plan changes.
- **Skills at two levels.** The plan may name method skills that shape the decomposition (named in the request, or matched by the coordinator from the installed skills); the coordinator reads them first and the plan records them. A task may name a skill that shapes how it is done; its brief gives the skill's name and path.
- **File claims in place of worktrees, as the industry does it.** A task names the files it may change, and tasks that run together own disjoint files. The script holds the claims in the saved state, hands out no task that claims a held file, and releases a claim when its task is finished. A node that finds it must change another file asks the script; it gets the file, or waits for the node that holds it. A write outside a claim cannot be stopped, so it is detected afterwards and reported. This works with or without git.
- **A later task must not break an earlier one.** Every finished task keeps its check. When a task finishes having changed a file that an earlier finished task also changed, the script runs those earlier checks again before it accepts the new work. A failure goes back to the node as a discrepancy, and the coordinator judges: repair, or reassess because the earlier result no longer holds. When all the nodes of a tranche are finished, the parent's check runs over them together.
- **Necessity is a score, and the bar rises** (15 December; replaces the two classes). Work found during the run is graded by the agent from 1 to 10 for how necessary it is, with its reason. Work at or above the threshold joins the plan and is done; work below it is parked, ranked by its score. The threshold starts low and rises as the run goes on, up to a maximum (about 8), so adding work gets harder the longer the run lasts. It rises with the amount of scope added or with working time, whichever comes sooner. The first plan is scored too. Only work that widens the scope is scored: a split, a second try and a repair are not, and nor is anything the user asks for. The scale is anchored to the request (10: the request names it or cannot be answered without it), and parked work can be scored again later. The user can set where it starts, where it stops and how fast it rises. What is necessary stays a judgement, and an agent makes it. When nothing above the threshold is left, the run does its closing steps (a report, for example, which the plan may name) and then offers the user the parked list: expand, or end. The imaginary run-through is `PARE-BACK.md` section 14.
- **Where there is no user.** A test may state that there is no user; its plan then holds no question for one. Separately, the user can turn on an assume-and-flag mode: the agent takes its best assumption, records it and reports it. Off by default. No scripted user.
- **Short tests for what the long trials cannot show:** whether the agent uses a method skill it is told to use, asks when it has too little information, reassesses on a surprise, parks optional work. Designed in `PARE-BACK.md` section 13.8.
- **A reassessment holds back only what it concerns.** Assumptions are numbered and shared ones are written once and inherited. A surprise that contradicts one holds every open node that carries it, wherever it is in the tree; any other surprise holds its own tranche. The rest carries on. The user can set this to hold the whole run.
- **Earlier checks run again once per tranche** by default, when it is quiet. The user can choose after every finished task instead.
- **The coordinator reads little.** It reads the fixed fields of a response, not the work behind it.
- **A check can be wrong.** A node may report that its check is wrong; the coordinator judges that as it judges any discrepancy.
- **Waiting shows the work so far.** When the run waits for the user, it prints the report as it stands.
- **A fresh agent challenges and judges, where sub-agents exist.** The same model in a fresh context with its own instructions (the node's brief, its response and the check points; find what is wrong; pass or fail per point with a reason). Never a different model. Its cost in time is still to be thought through. Isolation from the author's reasoning, never from the material. Every brief states the task and its limits, links to where the material is with a line on each, leaves the agent free to read further, and gives `Needs` as the way out when something is missing.
- **One limit.** A node that fails, is split, and whose children fail again goes to the user.
- **Signal and noise.** Each version gets two runs. A change counts as an improvement only when the sensor it was predicted to move did move, and the score difference is larger than the difference between two runs of the same arm. The full rule is in `PARE-BACK.md` section 10.
- **From the published work (section 7):** a node that fails its check is split, not tried again and again; and a parent node is finished by a synthesis step that answers the parent's question from its children's results, which is also where a gap in the split shows.

## 7. Published work on the same idea

No algorithm is proven best for how deep to plan before acting. The results that exist point the same way as the owner's choice.

- **ADaPT** (Prasad et al., NAACL 2024 Findings, https://arxiv.org/abs/2311.05772): try a task directly and decompose it only when that fails, recursively. Against a detailed plan made up front it scored 71.6% to 43.3% on ALFWorld, 44.0% to 17.0% on WebShop and 52.0% to 27.0% on TextCraft. Its reason: a fine-grained plan made before the facts are known rests on assumptions that turn out wrong.
- **ROMA** (February 2026, https://arxiv.org/abs/2602.01848): one loop at every node. An atomizer decides whether the node is atomic; if not, a planner splits it into a MECE graph of subtasks with dependencies, run in parallel where they allow; an aggregator combines the results upward.
- **HTN-Orchestrate** (October 2026, https://arxiv.org/abs/2610.22195): a task tree in which a node is decomposed only when the results it depends on are in; ready leaves run in parallel; the tree is rebuilt, keeping the evidence, when it cannot answer the question. On 200 BrowseComp questions, decomposing everything up front cost 1.5 points (92.0% to 90.5%) and switching off the rebuild cost 2.5.
- **Classical planning** (hierarchical task networks; Tsuneto, Hendler and Nau, 1996): no expansion order wins in every domain; putting off a decision until it is forced does well across the widest range.

These are orchestration programs. atomic-decompose is a skill that any agent in any harness can load, with other skills plugging into it.
