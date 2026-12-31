# Light inside the roadside shrubs

[Compare the left bank at 9.35 km](http://127.0.0.1:8711/growth.html?scene=tour&m=9350&yaw=-31&pitch=-7&fov=94). In the local lab switch off **Shrub shading** to see which shapes still repeat. Keep the same camera, wind phase, sun and hedge family.

The hedge mesh can look like a row of smooth cones in full light. The treatment breaks up each plant with three broad groups of shade. A stable direction from the root seed rotates these groups. They follow the sprays through a wind bend or a change of detail. The lower stems cool slightly. A separate, restrained highlight falls across the exposed shoots. The fine variation dies out by 45 m and the entire effect by 96 m. Only bamboo and coppice use the treatment. The alpha test, triangles, plant centres, texture bindings, sight holds and weather remain unchanged.

I tried a stronger version first. Its brightest shoots were too conspicuous. The second treatment reduced the strongest measured daylight change from 58.83 to 43.98 display levels. The four camera series covered 68 daylight, low light, overhead and rain comparisons. All 68 restores were exact and all geometry and submission counts agreed. In 42 paired timing blocks the median change was −0.002 ms. A repeated row remains conspicuous near 7.35 km. The [local bamboo trial](SKY_BRANCHCUT.md) is separate.

Run `node --test site/sky-brush.test.mjs` for the profile and shader checks. These are local lighting estimates. There is no new botanical observation or native shader binding.
