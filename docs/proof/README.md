# Proof videos (Part 15)

Four short test videos, rendered on a CPU at 480p with the free Kokoro ONNX voice. Only the contact sheets are kept
here (one frame per shot + the ending, made by the self-review). The videos themselves are not in git.

Make one again (about 5 minutes on a 4-core CPU):

```
python -m storyforge.make --script docs/proof/a_elevator_city_night.txt \
    --plan docs/proof/a_elevator_city_night_plan.json --res 480p --out a.mp4
```

| Sheet | Topic | What it shows |
|---|---|---|
| `a_elevator_city_night.jpg` | How an elevator works, big city at night | the tower in a lit-up night city (windows, street lamps, cars), ropes, sheave, counterweight, motor, governor, brakes, doors with a passenger, overview |
| `b_jet_engine_hangar.jpg` | How a jet engine works, hangar | the engine with its nacelle and smooth fan blades, the casing cut open around the fan, compressor, combustor, turbine stages, exhaust, a filled hangar |
| `c_car_engine_garage.jpg` | How a car engine works, garage | the engine in the car with the hood open, cut-open cylinders with coloured gas per stroke, valves, spark, rods, flywheel, timing belt, garage overview |
| `d_kitchen_fridge_microwave.jpg` | A fridge and a microwave in a kitchen | the microwave ON the counter, the fridge cut open (shelves, food, coils, compressor), the magnetron, food heating, kitchen overview |

## Found by these videos and fixed in the system (works for every object and topic)

* **Night:** the filmed machine sank into the blue city. Now every night shot gets a soft, warm work light near
  the subject, on the camera's side (`World._night_key`). It stays night, but the subject reads clearly.
* **Hero shots:** the faint "ghost" of the machine in front of the hero part made a big white haze near the lens.
  Now the ghost is cut by the hero part's own cut plane, so nothing of it stands between the lens and the part.
* **Labels on hidden parts:** a shot of the whole jet engine with a label on the exhaust was filmed from the front,
  so the label pointed through the engine. Now the camera turns to the side where the labelled part can be seen
  (`World._label_part` + `_clear_side`).
* **Floating objects in the ending:** the overview left the kitchen counter out (as a "wall in the way") and the
  microwave hung in the air. Now a counter, desk, table or ceiling panel that holds an object up is never left out
  (`World._holders`).
* **City cost without downloaded models:** each stand-in car (33 parts) cost 33 instanced draws per car type. Now
  every city object is merged by look first (`city.by_look`): ~12 draws per car type, same picture.
* **Name matching:** "space laser 3000" turned into a space base. A fuzzy match of a name with several words must
  now share its main noun, else the safe stand-in (a crate) is used.

## Still weak (not fixed)

* The rope "snap" close-up (a): after the snap the ropes whip up out of the picture and the lower part of the
  frame is dark for the rest of the shot (by design: we watch them go, but it reads as an empty frame).
* Hero shots inside dense machines (the car engine's connecting rod): the faint ghost of the engine block BEHIND the
  part still stacks up into a light haze.
* A long thin part filmed from the side in a tall frame (the jet's shafts) is small in the picture.
* Close shots inside the elevator tower show large plain wall planes around thin parts (ropes).
