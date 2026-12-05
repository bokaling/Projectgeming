# Licenses of downloaded 3D model packs

StoryForge only uses packs whose own license file says **CC0 1.0** (public domain: free for commercial use, changes allowed, no credit needed; we name the authors as a thank-you). `tools/fetch_assets.py` reads each pack's license file after downloading and deletes the pack if it is not CC0 (CC BY, non commercial, no derivatives or an unknown license are never used). The files live in `MyDrive/StoryForge/library/models/<pack>/` (Colab) or `~/StoryForge/library/models/` and are never committed to git.

| Pack (folder) | Author | Where it comes from | License | Checked by |
|---|---|---|---|---|
| `kaykit_city` | Kay Lousberg (KayKit) | https://github.com/KayKit-Game-Assets/KayKit-City-Builder-Bits-1.0 (https://kaylousberg.itch.io/city-builder-bits) | CC0 1.0 | repo LICENSE + README (models: CC0) |
| `kaykit_furniture` | Kay Lousberg (KayKit) | https://github.com/KayKit-Game-Assets/KayKit-Furniture-Bits-1.0 (https://kaylousberg.itch.io/furniture-bits) | CC0 1.0 | repo LICENSE + README (models: CC0) |
| `kaykit_restaurant` | Kay Lousberg (KayKit) | https://github.com/KayKit-Game-Assets/KayKit-Restaurant-Bits-1.0 (https://kaylousberg.itch.io/restaurant-bits) | CC0 1.0 | repo LICENSE + README (models: CC0) |
| `kaykit_space` | Kay Lousberg (KayKit) | https://github.com/KayKit-Game-Assets/KayKit-Space-Base-Bits-1.0 (https://kaylousberg.itch.io/space-base-bits) | CC0 1.0 | repo LICENSE + README (models: CC0) |
| `kenney_city` | Kenney (kenney.nl) | https://github.com/KenneyNL/Starter-Kit-City-Builder (https://github.com/KenneyNL/Starter-Kit-City-Builder) | CC0 1.0 | repo LICENSE + README (models: CC0) |
| `kenney_racing` | Kenney (kenney.nl) | https://github.com/KenneyNL/Starter-Kit-Racing (https://github.com/KenneyNL/Starter-Kit-Racing) | CC0 1.0 | repo LICENSE + README (models: CC0) |
| `kenney_city_roads` | Kenney (kenney.nl) | https://kenney.nl/assets/city-kit-roads | CC0 1.0 | License.txt inside the zip |
| `kenney_city_commercial` | Kenney (kenney.nl) | https://kenney.nl/assets/city-kit-commercial | CC0 1.0 | License.txt inside the zip |
| `kenney_city_suburban` | Kenney (kenney.nl) | https://kenney.nl/assets/city-kit-suburban | CC0 1.0 | License.txt inside the zip |
| `kenney_city_industrial` | Kenney (kenney.nl) | https://kenney.nl/assets/city-kit-industrial | CC0 1.0 | License.txt inside the zip |
| `kenney_car_kit` | Kenney (kenney.nl) | https://kenney.nl/assets/car-kit | CC0 1.0 | License.txt inside the zip |
| `kenney_furniture_kit` | Kenney (kenney.nl) | https://kenney.nl/assets/furniture-kit | CC0 1.0 | License.txt inside the zip |
| `kenney_building_kit` | Kenney (kenney.nl) | https://kenney.nl/assets/building-kit | CC0 1.0 | License.txt inside the zip |
| `polyhaven` | Poly Haven contributors | https://polyhaven.com/models | CC0 1.0 | polyhaven.com: every asset CC0 |
| `quaternius_<name>` (by hand: `--zip`) | Quaternius | https://quaternius.com | CC0 1.0 | License.txt inside the zip |

Code that only ships next to the models (the Kenney starter kits' Godot scripts, MIT) is not downloaded.

## Models used by name (`storyforge/world/imported.py`)

| Object | Pack | File |
|---|---|---|
| sofa | kaykit_furniture | couch_pillows.gltf |
| armchair | kaykit_furniture | armchair_pillows.gltf |
| chair | kaykit_furniture | chair_A.gltf |
| footstool | kaykit_furniture | chair_stool.gltf |
| bed | kaykit_furniture | bed_double_A.gltf |
| dining_table | kaykit_furniture | table_medium_long.gltf |
| coffee_table | kaykit_furniture | table_low.gltf |
| bookshelf | kaykit_furniture | shelf_B_large_decorated.gltf |
| cabinet | kaykit_furniture | cabinet_medium_decorated.gltf |
| floor_lamp | kaykit_furniture | lamp_standing.gltf |
| table_lamp | kaykit_furniture | lamp_table.gltf |
| cactus | kaykit_furniture | cactus_medium_A.gltf |
| rug | kaykit_furniture | rug_rectangle_stripes_A.gltf |
| picture_frame | kaykit_furniture | pictureframe_large_A.gltf |
| books | kaykit_furniture | book_set.gltf |
| stove | kaykit_restaurant | stove_single.gltf |
| oven | kaykit_restaurant | oven.gltf |
| kitchen_cabinet | kaykit_restaurant | kitchencabinet.gltf |
| worktop | kaykit_restaurant | kitchencounter_straight_A_backsplash.gltf |
| kitchen_sink | kaykit_restaurant | kitchencounter_sink_backsplash.gltf |
| extractor_hood | kaykit_restaurant | extractorhood.gltf |
| kitchen_table | kaykit_restaurant | kitchentable_A.gltf |
| cutting_board | kaykit_restaurant | cuttingboard.gltf |
| knife | kaykit_restaurant | knife.gltf |
| frying_pan | kaykit_restaurant | pan_A.gltf |
| cooking_pot | kaykit_restaurant | pot_A.gltf |
| plate | kaykit_restaurant | plate.gltf |
| bowl | kaykit_restaurant | bowl.gltf |
| jar | kaykit_restaurant | jar_A_medium.gltf |
| ketchup | kaykit_restaurant | ketchup.gltf |
| paper_towel | kaykit_restaurant | papertowel.gltf |
| dish_rack | kaykit_restaurant | dishrack_plates.gltf |
| burger | kaykit_restaurant | food_burger.gltf |
| carrot | kaykit_restaurant | food_ingredient_carrot.gltf |
| tomato | kaykit_restaurant | food_ingredient_tomato.gltf |
| onion | kaykit_restaurant | food_ingredient_onion.gltf |
| potato | kaykit_restaurant | food_ingredient_potato.gltf |
| cheese | kaykit_restaurant | food_ingredient_cheese.gltf |
| lettuce | kaykit_restaurant | food_ingredient_lettuce.gltf |
| steak | kaykit_restaurant | food_ingredient_steak.gltf |
| stew | kaykit_restaurant | food_stew.gltf |
| vegetable_crate | kaykit_restaurant | crate_carrots.gltf |
| taxi | kaykit_city | car_taxi.gltf |
| police_car | kaykit_city | car_police.gltf |
| hatchback | kaykit_city | car_hatchback.gltf |
| station_wagon | kaykit_city | car_stationwagon.gltf |
| lamp_post | kaykit_city | streetlight.gltf |
| traffic_light | kaykit_city | trafficlight_A.gltf |
| fire_hydrant | kaykit_city | firehydrant.gltf |
| dumpster | kaykit_city | dumpster.gltf |
| bench | kaykit_city | bench.gltf |
| bush | kaykit_city | bush.gltf |
| trash_bag | kaykit_city | trash_A.gltf |
| apartment_building | kaykit_city | building_D_withoutBase.gltf |
| shop_building | kaykit_city | building_A_withoutBase.gltf |
| small_building | kenney_city | building-small-a.glb |
| garage_building | kenney_city | building-garage.glb |
| fountain | kenney_city | pavement-fountain.glb |
| pickup_truck | kenney_racing | vehicle-truck-red.glb |
| motorcycle | kenney_racing | vehicle-motorcycle.glb |
| moon_lander | kaykit_space | lander_A.gltf |
| base_module | kaykit_space | basemodule_A.gltf |
| base_garage | kaykit_space | basemodule_garage.gltf |
| landing_pad | kaykit_space | landingpad_large.gltf |
| drill_rig | kaykit_space | drill_structure.gltf |
| space_truck | kaykit_space | spacetruck.gltf |
| cargo_pod | kaykit_space | cargo_A.gltf |
| planet_rocks | kaykit_space | rocks_A.gltf |
