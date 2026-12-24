# Custom agents, MCP tools and memory come after M9

Date: 2026-12-24. Status: Proposed, to confirm with both developers.

The product owner asked for agents that users create themselves: the work it does, its voice, the tools and MCP servers it may use, and memory that carries across meetings. The design is in section 4.4 of the design doc.

The roadmap now has M10 (custom agents and memory) and M11 (MCP tools) after M9, and hardening and demo moved from M10 to M12. Two pieces of groundwork are pulled earlier so M10 does not rework the base: the first agent migration in M5 already has owner, instructions, voice id, tool grants and a config snapshot, and the M9 slow lane is one generic executor with a tool registry, not fixed Research and Task nodes.

Needs the project owner's agreement: agent memory notes outlive the 30 day transcript limit; custom agents are private to their owner, with no sharing; there are no user-typed MCP URLs and no per-user MCP credentials in version one; and other participants cannot see or delete notes that mention them (everyone is told an agent keeps notes, but only the owner reads them, and the host can remove them by deleting the meeting's data).

A shared library of other people's agents was considered and dropped on 2026-12-24. Custom agents stay private to their owner.

Built-in agents can use extra tools too. Each user picks them for their own use, stored per user and applied when that user adds the agent, so nobody can change a shared definition. Built-ins keep no memory in the first version.

If time runs short, cut in this order: MCP write tools, all of M11, voice previews, memory editing. Keep forgetting and the deletion cascade. If those cannot be finished, ship without memory.
