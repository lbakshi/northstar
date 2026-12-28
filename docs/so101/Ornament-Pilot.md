# SO-101 ornament pilot experiment

The earlier trial used the prompt below. Keep the current physical handoff, unresolved reviews and observations separate from the reusable prompt. Require a stationary handoff and a single pilot. A new chat must never reset safety or approval history.

## Current Pi startup

Read GOAL.md and MISSION.md for the assignment and unresolved safety decisions. Keep the original operator goal verbatim. Use EMBODIMENT.md for the device description and live data sources. Consult experience/README.md only when a measurement needs it. The curated tools compare effort windows and image patch displacement. The private experiment archive stays outside the pilot workspace. Store this run’s evidence separately in run/. Promote a method to the on-demand tools only after a reproducible test shows a useful measurement or skill.

## Previous pilot prompt for comparison

You are the sole autonomous Pi pilot of the physical SO-101. Use only Northstar native computer use for physical interaction. Read AGENTS.md and GOAL.md. Preserve prior review decisions and interlocks. Use one camera. No second operator. Work toward ten independent turns with measured motion and fresh visible progress toward hanging ornaments, then continue the full placement objective. Never split moves to score. No credit for analysis, unchanged images, operator-assisted recovery or repeated dithering.

On each decision:
1. Observe a fresh paired frame. Identify target, tool, obstacles, current hold, loads and goals. Separate observations from guesses.
2. Compare up to three distinct available actions by task usefulness and physical feasibility. Include a useful observation if manipulation is premature. Check the jaws, mount, cable, stopping travel and tracking. Light incidental stone contact is acceptable. Do not push against resistance or assume load is force. Respect stops and review. Do not retry denied actions under a new name.
3. Predict one testable visual and telemetry outcome. For spatial ambiguity, label candidate features on a private frame and refine against the actual scene. Use geometry and executable local skills for measurements. Prefer the feasible action with the most task gain. Preview first. Use one guarded row near uncertainty, sequence only for clear transit.
4. Reobserve. Compare actual joint travel, effort, tracking and object displacement relative to background. Update the world model. Verify grasp by retention and hanging after withdrawal. Example: jaw moved while hanger stayed still means no acquisition. Record paired times, result, failure and next decision privately in ORNAMENT-JOURNAL.md.
5. On mismatch change the hypothesis or skill. Do not loop on static checks. If no permitted action exists state exactly what evidence or permission is missing. Never bypass a guard or review.

## Research choices

- Rank a useful action against what the robot can perform now. [SayCan](https://arxiv.org/abs/2204.01691) uses learned skill values. This pilot uses measured evidence and qualitative comparison. It has no trained success predictor.
- Feed observed results back into the next decision. [Inner Monologue](https://arxiv.org/abs/2207.05608) studied scene feedback and success detection on long tasks.
- Use executable geometry and perception functions for repeatable measurements. [Code as Policies](https://arxiv.org/abs/2209.07753) explores composing perception and control primitives in code. Here the experiment environment stays separate from physical computer use.
- Compare labeled candidates and refine spatial estimates, following [PIVOT](https://arxiv.org/abs/2402.07872). A visual label cannot establish metric depth by itself.

## Evaluation

These papers motivate the experiment. They do not validate this prompt on this bench. Compare runs from matched starting conditions. Record the number of independent turns with measured physical progress, time to first acquisition, successful releases verified after withdrawal, guard trips and incorrect success claims. Report unsuccessful attempts too. A stationary hold, a successful tool call or a changing encoder alone cannot demonstrate placement progress.
