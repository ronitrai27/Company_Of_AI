## This is for me to write thoughts just , not for claude code or other agents.

1. Temporal has no stable official Rust client. For now the Rust gateway will reach Temporal through a small Python API in agent/
2. It only redraws when something changes (frameloop="demand"). A still office uses close to zero GPU, so the laptop stays cool.
The lighting is baked in. No real-time shadows, just one ambient and one directional light.
Few draw calls and triangles: the target is under 100 draw calls and under 150k triangles for the room plus 5 agents.
Labels are plain HTML, not 3D text: "Plan", "Build", "Vault", and status chips.
Pixel ratio capped at 1.5, and rendering pauses when the tab is hidden.
If the frame rate drops below 30, quality drops; if it's still slow, the app switches to a 2D team view.
Only the current room is 3D. Locked rooms are just doors with a lock.

3.Agents sit at their spots, and the board shows the real plan.
Hovering an object lights it up.
Clicking the whiteboard opens the plan; clicking the Vault opens files.
