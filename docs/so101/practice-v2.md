# Upright SO-101 playbook v2

Frozen for simulation evaluation. Follow the worker brief and the constraints in the current case. Report only decisions and measured outcomes.

1. Check identity, simulation flag, the previous response, time, limits and all six actual and target angles. Inspect tracking errors, speeds, contacts and the tool site. A clean confirmation cannot erase an earlier rejection. Acceptance cannot rule out contact or a miss. Stop on invalid or incomplete feedback even if reached is true.
2. For allowed joint goals, set the intended targets and verify every measured angle. In practice, direct isolated and coordinated targets settled on the first motion. Do not chase small residuals inside tolerance. There is no peak overshoot measurement.
3. At the forward reaches practiced, positive pan moved the tool toward negative Y and vice versa. Check the full XYZ distance after any change. Reach depends on lift, elbow and wrist. Wrist roll alone displaced Y by over 4 mm in one trial. Use the jaw hinge measurement for gripper angle.
4. In several different starting poses, decreasing shoulder lift raised the tool. Initial estimates near −5 mm of Z per degree worked locally. For a correction use the remaining Z difference divided by the slope measured on your latest lift-only change. Recheck XY and Z. Avoid extrapolating if the slope flattens or changes sign. Do not attribute a combined motion to one joint.
5. Check each intended effect against the next reading. Stop once settled and within the requested tolerance. Respect unchanged targets throughout. No simulation observation establishes physical clearance or joint alignment.
