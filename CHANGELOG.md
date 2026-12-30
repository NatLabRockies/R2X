# Changelog

## [2.3.1](https://github.com/NatLabRockies/R2X/compare/r2x-v2.3.0...r2x-v2.3.1) (2026-12-30)


### Bug Fixes

* address commit property with corrected schema and description ([#386](https://github.com/NatLabRockies/R2X/issues/386)) ([cf9a9f4](https://github.com/NatLabRockies/R2X/commit/cf9a9f48a9820fcd9265ecf496d4270455cb272a))
* address name collisions on load components ([#388](https://github.com/NatLabRockies/R2X/issues/388)) ([b226f1e](https://github.com/NatLabRockies/R2X/commit/b226f1eda3067d9f6e3bf058274ccdd9f487366b))
* address naming repetition on b2b and thermal generators ([#376](https://github.com/NatLabRockies/R2X/issues/376)) ([1b13478](https://github.com/NatLabRockies/R2X/commit/1b13478b375bbcff17a2151e5feaae6ce0f6dbab))
* address reserves scaling ([#397](https://github.com/NatLabRockies/R2X/issues/397)) ([e5a83e8](https://github.com/NatLabRockies/R2X/commit/e5a83e8a434656da1f1f3a23c6c649b3d902c9be))
* convert ReEDS fom costs to PLEXOS per-kW units ([#385](https://github.com/NatLabRockies/R2X/issues/385)) ([8533465](https://github.com/NatLabRockies/R2X/commit/8533465db9017c882360d1d553c8ae7c21826f52))
* preserve region demand alongside node-level fixed loads ([#399](https://github.com/NatLabRockies/R2X/issues/399)) ([0ba08bb](https://github.com/NatLabRockies/R2X/commit/0ba08bb0ceb8d3370911b904ba2ed6a253be8799))
* preserve reserve memberships in ReEDS-to-PLEXOS translation ([#400](https://github.com/NatLabRockies/R2X/issues/400)) ([a053638](https://github.com/NatLabRockies/R2X/commit/a05363804d6ec79d67b146da31222dfd45ff863d))
* resolve p2s translation issues on hydro ts and components ([#389](https://github.com/NatLabRockies/R2X/issues/389)) ([0dedd1c](https://github.com/NatLabRockies/R2X/commit/0dedd1cb917768264503e4a124b18ffd75bce60f))
* standardize PowerLoad units across R2X translators ([#402](https://github.com/NatLabRockies/R2X/issues/402)) ([a8ef350](https://github.com/NatLabRockies/R2X/commit/a8ef350e124278bc85978e03a4c2a6cf841366b6))
* transformer and line-property translation ([#395](https://github.com/NatLabRockies/R2X/issues/395)) ([281d14c](https://github.com/NatLabRockies/R2X/commit/281d14cbcc9f45a35fbfa0be8f2fc1c903b103b1))

## [2.3.0](https://github.com/NatLabRockies/R2X/compare/r2x-v2.2.0...r2x-v2.3.0) (2026-11-28)


### Features

* add can imports/exports generators and demand when enabled in reeds parser ([#351](https://github.com/NatLabRockies/R2X/issues/351)) ([0d131cd](https://github.com/NatLabRockies/R2X/commit/0d131cd3f3ba0afa458118512bbd0877dfd9ec35))
* Add opt-in PLEXOS Fuel objects in r2p translation with proper memberships ([#354](https://github.com/NatLabRockies/R2X/issues/354)) ([57448e7](https://github.com/NatLabRockies/R2X/commit/57448e7691da6f16deb2145aa4decfd1f7484fa1))
* enable can-imports translation if parser allows it ([#323](https://github.com/NatLabRockies/R2X/issues/323)) ([a5801e0](https://github.com/NatLabRockies/R2X/commit/a5801e0bba1d9bf32581227a49b644771ef6f4ab))
* **r2x-reeds-to-plexos:** fallback ramp rate for missing generators and correct translation units ([#361](https://github.com/NatLabRockies/R2X/issues/361)) ([4815cc7](https://github.com/NatLabRockies/R2X/commit/4815cc70d992b693714c8705b7c0acb6ee1926b1))


### Bug Fixes

* address plexos to sienna remaining bugs on object and class translations ([#355](https://github.com/NatLabRockies/R2X/issues/355)) ([12296b5](https://github.com/NatLabRockies/R2X/commit/12296b5c16b5a48ae1e73e26764000110b41b0fe))
* address plexos-to-sienna rountrip issues for mixed components ([#371](https://github.com/NatLabRockies/R2X/issues/371)) ([f85c0b3](https://github.com/NatLabRockies/R2X/commit/f85c0b3631c11ce3519c8e6176ab6a9d2550a8e6))
* default ReEDS line conductance in rules ([#337](https://github.com/NatLabRockies/R2X/issues/337)) ([1988544](https://github.com/NatLabRockies/R2X/commit/19885442e37cdd4951dd64a693ea590b0f8c83e3))
* Fix Sienna reserve requirement timeseries scaling ([#313](https://github.com/NatLabRockies/R2X/issues/313)) ([c37d186](https://github.com/NatLabRockies/R2X/commit/c37d1865bfb8a94d11fc84e99990d8033f25d40c))
* Preserve ReEDS directional limits in Sienna AreaInterchange ([#314](https://github.com/NatLabRockies/R2X/issues/314)) ([8135d3f](https://github.com/NatLabRockies/R2X/commit/8135d3f043158bb2870925b29599456bedd6b5f1))
* **reeds:** pin PCM startup contract and verify PLEXOS export ([#340](https://github.com/NatLabRockies/R2X/issues/340)) ([6a71770](https://github.com/NatLabRockies/R2X/commit/6a717708edbea0ee4bb29bd54a684df2ea37b822))
* resolve prek issues and min errors on reeds translation ([#319](https://github.com/NatLabRockies/R2X/issues/319)) ([bad738d](https://github.com/NatLabRockies/R2X/commit/bad738dbffe21fa329f2131d6ba103d4fff27d60))
* resolve r2x translations to match r2x-core updated codebase ([#357](https://github.com/NatLabRockies/R2X/issues/357)) ([b72e424](https://github.com/NatLabRockies/R2X/commit/b72e424f0db75773c0dfd9efb0a6fd6985772e76))
* update property fields and getters to match latest db components ([#329](https://github.com/NatLabRockies/R2X/issues/329)) ([f7cca87](https://github.com/NatLabRockies/R2X/commit/f7cca8710a71c4e18da93c055764f67e2f59fe6a))
* update ramp rates calculation to min divider MW ([#350](https://github.com/NatLabRockies/R2X/issues/350)) ([b39c243](https://github.com/NatLabRockies/R2X/commit/b39c24322fce1c168ec46f66dd2f8e7c0b5f2515))


### Documentation

* Add ReEDS-Sienna-PLEXOS translation reference page ([#308](https://github.com/NatLabRockies/R2X/issues/308)) ([0cc4e60](https://github.com/NatLabRockies/R2X/commit/0cc4e60fedbe9b9285d133c571dca8c8d9e15e94))
* align central guides and workspace translator documentation ([#344](https://github.com/NatLabRockies/R2X/issues/344)) ([164dea0](https://github.com/NatLabRockies/R2X/commit/164dea0ccef556bba69c14327e9e11a1bc43f327))
* migrate site to Astro ([#326](https://github.com/NatLabRockies/R2X/issues/326)) ([39be9d1](https://github.com/NatLabRockies/R2X/commit/39be9d19a1833b3e736e9039b29292a4e6819778))
* refresh translation guidance ([#325](https://github.com/NatLabRockies/R2X/issues/325)) ([fe12a1c](https://github.com/NatLabRockies/R2X/commit/fe12a1c480af9999e75309d450a4992e03c03249))
* simplify release links and separate publishing ([#342](https://github.com/NatLabRockies/R2X/issues/342)) ([89044d9](https://github.com/NatLabRockies/R2X/commit/89044d985364661741503d07db59ded307dfee93))


### Build

* **deps-dev:** bump ruff from 0.15.22 to 0.16.10 ([#318](https://github.com/NatLabRockies/R2X/issues/318)) ([cd7491d](https://github.com/NatLabRockies/R2X/commit/cd7491db35c3bd67b103a6ef2ea9e9d2ae448566))
* **deps-dev:** update uv-build requirement from &lt;0.9.0,&gt;=0.8.22 to &gt;=0.8.22,&lt;0.13.0 ([#317](https://github.com/NatLabRockies/R2X/issues/317)) ([1ef0210](https://github.com/NatLabRockies/R2X/commit/1ef021040d3eec65eb9ea8f42603395d767775c8))
* **deps:** bump actions/download-artifact from 4.3.0 to 8.0.2 ([#339](https://github.com/NatLabRockies/R2X/issues/339)) ([09f7110](https://github.com/NatLabRockies/R2X/commit/09f7110c78d2fc46cee87c247f01bb74f5603c2c))
* **deps:** bump actions/upload-artifact from 7.0.1 to 7.0.2 ([#338](https://github.com/NatLabRockies/R2X/issues/338)) ([11f5052](https://github.com/NatLabRockies/R2X/commit/11f50525745ca915fd49c9af6749aab215954ab1))
* **deps:** bump astral-sh/setup-uv from 9.0.0 to 10.2.0 ([#335](https://github.com/NatLabRockies/R2X/issues/335)) ([2b6a9de](https://github.com/NatLabRockies/R2X/commit/2b6a9dea2cceefd734748b728b9cffb5fbb2b392))
* **deps:** bump codecov/codecov-action from 7.0.0 to 7.1.1 ([#334](https://github.com/NatLabRockies/R2X/issues/334)) ([82c5e4d](https://github.com/NatLabRockies/R2X/commit/82c5e4d6855ecdb18eb1852207ec222bf2328acf))
* **deps:** require r2x-reeds &gt;=0.9.3,&lt;1.0.0 ([#341](https://github.com/NatLabRockies/R2X/issues/341)) ([6169078](https://github.com/NatLabRockies/R2X/commit/616907804e75778afc03740718a40c72c211f10a))

## [2.3.0](https://github.com/NatLabRockies/R2X/compare/r2x-v2.2.0...r2x-v2.3.0) (2026-11-28)


### Features

* add can imports/exports generators and demand when enabled in reeds parser ([#351](https://github.com/NatLabRockies/R2X/issues/351)) ([0d131cd](https://github.com/NatLabRockies/R2X/commit/0d131cd3f3ba0afa458118512bbd0877dfd9ec35))
* Add opt-in PLEXOS Fuel objects in r2p translation with proper memberships ([#354](https://github.com/NatLabRockies/R2X/issues/354)) ([57448e7](https://github.com/NatLabRockies/R2X/commit/57448e7691da6f16deb2145aa4decfd1f7484fa1))
* enable can-imports translation if parser allows it ([#323](https://github.com/NatLabRockies/R2X/issues/323)) ([a5801e0](https://github.com/NatLabRockies/R2X/commit/a5801e0bba1d9bf32581227a49b644771ef6f4ab))
* **r2x-reeds-to-plexos:** fallback ramp rate for missing generators and correct translation units ([#361](https://github.com/NatLabRockies/R2X/issues/361)) ([4815cc7](https://github.com/NatLabRockies/R2X/commit/4815cc70d992b693714c8705b7c0acb6ee1926b1))


### Bug Fixes

* address plexos to sienna remaining bugs on object and class translations ([#355](https://github.com/NatLabRockies/R2X/issues/355)) ([12296b5](https://github.com/NatLabRockies/R2X/commit/12296b5c16b5a48ae1e73e26764000110b41b0fe))
* address plexos-to-sienna rountrip issues for mixed components ([#371](https://github.com/NatLabRockies/R2X/issues/371)) ([f85c0b3](https://github.com/NatLabRockies/R2X/commit/f85c0b3631c11ce3519c8e6176ab6a9d2550a8e6))
* default ReEDS line conductance in rules ([#337](https://github.com/NatLabRockies/R2X/issues/337)) ([1988544](https://github.com/NatLabRockies/R2X/commit/19885442e37cdd4951dd64a693ea590b0f8c83e3))
* Fix Sienna reserve requirement timeseries scaling ([#313](https://github.com/NatLabRockies/R2X/issues/313)) ([c37d186](https://github.com/NatLabRockies/R2X/commit/c37d1865bfb8a94d11fc84e99990d8033f25d40c))
* Preserve ReEDS directional limits in Sienna AreaInterchange ([#314](https://github.com/NatLabRockies/R2X/issues/314)) ([8135d3f](https://github.com/NatLabRockies/R2X/commit/8135d3f043158bb2870925b29599456bedd6b5f1))
* **reeds:** pin PCM startup contract and verify PLEXOS export ([#340](https://github.com/NatLabRockies/R2X/issues/340)) ([6a71770](https://github.com/NatLabRockies/R2X/commit/6a717708edbea0ee4bb29bd54a684df2ea37b822))
* resolve prek issues and min errors on reeds translation ([#319](https://github.com/NatLabRockies/R2X/issues/319)) ([bad738d](https://github.com/NatLabRockies/R2X/commit/bad738dbffe21fa329f2131d6ba103d4fff27d60))
* resolve r2x translations to match r2x-core updated codebase ([#357](https://github.com/NatLabRockies/R2X/issues/357)) ([b72e424](https://github.com/NatLabRockies/R2X/commit/b72e424f0db75773c0dfd9efb0a6fd6985772e76))
* update property fields and getters to match latest db components ([#329](https://github.com/NatLabRockies/R2X/issues/329)) ([f7cca87](https://github.com/NatLabRockies/R2X/commit/f7cca8710a71c4e18da93c055764f67e2f59fe6a))
* update ramp rates calculation to min divider MW ([#350](https://github.com/NatLabRockies/R2X/issues/350)) ([b39c243](https://github.com/NatLabRockies/R2X/commit/b39c24322fce1c168ec46f66dd2f8e7c0b5f2515))


### Documentation

* Add ReEDS-Sienna-PLEXOS translation reference page ([#308](https://github.com/NatLabRockies/R2X/issues/308)) ([0cc4e60](https://github.com/NatLabRockies/R2X/commit/0cc4e60fedbe9b9285d133c571dca8c8d9e15e94))
* align central guides and workspace translator documentation ([#344](https://github.com/NatLabRockies/R2X/issues/344)) ([164dea0](https://github.com/NatLabRockies/R2X/commit/164dea0ccef556bba69c14327e9e11a1bc43f327))
* migrate site to Astro ([#326](https://github.com/NatLabRockies/R2X/issues/326)) ([39be9d1](https://github.com/NatLabRockies/R2X/commit/39be9d19a1833b3e736e9039b29292a4e6819778))
* refresh translation guidance ([#325](https://github.com/NatLabRockies/R2X/issues/325)) ([fe12a1c](https://github.com/NatLabRockies/R2X/commit/fe12a1c480af9999e75309d450a4992e03c03249))
* simplify release links and separate publishing ([#342](https://github.com/NatLabRockies/R2X/issues/342)) ([89044d9](https://github.com/NatLabRockies/R2X/commit/89044d985364661741503d07db59ded307dfee93))


### Build

* **deps-dev:** bump ruff from 0.15.22 to 0.16.10 ([#318](https://github.com/NatLabRockies/R2X/issues/318)) ([cd7491d](https://github.com/NatLabRockies/R2X/commit/cd7491db35c3bd67b103a6ef2ea9e9d2ae448566))
* **deps-dev:** update uv-build requirement from &lt;0.9.0,&gt;=0.8.22 to &gt;=0.8.22,&lt;0.13.0 ([#317](https://github.com/NatLabRockies/R2X/issues/317)) ([1ef0210](https://github.com/NatLabRockies/R2X/commit/1ef021040d3eec65eb9ea8f42603395d767775c8))
* **deps:** bump actions/download-artifact from 4.3.0 to 8.0.2 ([#339](https://github.com/NatLabRockies/R2X/issues/339)) ([09f7110](https://github.com/NatLabRockies/R2X/commit/09f7110c78d2fc46cee87c247f01bb74f5603c2c))
* **deps:** bump actions/upload-artifact from 7.0.1 to 7.0.2 ([#338](https://github.com/NatLabRockies/R2X/issues/338)) ([11f5052](https://github.com/NatLabRockies/R2X/commit/11f50525745ca915fd49c9af6749aab215954ab1))
* **deps:** bump astral-sh/setup-uv from 9.0.0 to 10.2.0 ([#335](https://github.com/NatLabRockies/R2X/issues/335)) ([2b6a9de](https://github.com/NatLabRockies/R2X/commit/2b6a9dea2cceefd734748b728b9cffb5fbb2b392))
* **deps:** bump codecov/codecov-action from 7.0.0 to 7.1.1 ([#334](https://github.com/NatLabRockies/R2X/issues/334)) ([82c5e4d](https://github.com/NatLabRockies/R2X/commit/82c5e4d6855ecdb18eb1852207ec222bf2328acf))
* **deps:** require r2x-reeds &gt;=0.9.3,&lt;1.0.0 ([#341](https://github.com/NatLabRockies/R2X/issues/341)) ([6169078](https://github.com/NatLabRockies/R2X/commit/616907804e75778afc03740718a40c72c211f10a))

## [2.2.0](https://github.com/NatLabRockies/R2X/compare/r2x-v2.1.0...r2x-v2.2.0) (2026-08-13)


### Features

* update translation to match latest EI codebase ([#307](https://github.com/NatLabRockies/R2X/issues/307)) ([3719f3f](https://github.com/NatLabRockies/R2X/commit/3719f3fe12e5e7f61f16547d17a2c1871af794b7))


### Bug Fixes

* bump dependencies for correctly release on r2x ([#301](https://github.com/NatLabRockies/R2X/issues/301)) ([68aa5d6](https://github.com/NatLabRockies/R2X/commit/68aa5d6923cf0126b3d48e37ad6e7b36edda1ac4))
* Fix ReEDS-Sienna natural unit serialization ([#311](https://github.com/NatLabRockies/R2X/issues/311)) ([399d173](https://github.com/NatLabRockies/R2X/commit/399d1732e60386c6a27b5697d2c5ee82107f9a04))
* Map ReEDS hydro by operating mode in Sienna ([#305](https://github.com/NatLabRockies/R2X/issues/305)) ([3336fed](https://github.com/NatLabRockies/R2X/commit/3336fed870a00c2bcc292e1985b459e539896332))
* mix fixes across packages based on recent runs and observations ([#289](https://github.com/NatLabRockies/R2X/issues/289)) ([8f1e6f5](https://github.com/NatLabRockies/R2X/commit/8f1e6f5e9157b65d7d7cf9577be6211c9632c756))
* Normalize Sienna max_active_power timeseries ([#304](https://github.com/NatLabRockies/R2X/issues/304)) ([3a77498](https://github.com/NatLabRockies/R2X/commit/3a774987330ac48f3a4087f9f491793bc9627f49))
* ReEDS consuming technology mapping in Sienna ([#312](https://github.com/NatLabRockies/R2X/issues/312)) ([e3ebd67](https://github.com/NatLabRockies/R2X/commit/e3ebd6770f1fe7f28319c587855b73edebcab4d7))
* ReEDS data center demand mapping to Sienna ([#297](https://github.com/NatLabRockies/R2X/issues/297)) ([5c0fcb3](https://github.com/NatLabRockies/R2X/commit/5c0fcb36f7ae7653ec1c545a2a792ec7cff4b87f))
* ReEDS hydro operating mode translation to PLEXOS ([#306](https://github.com/NatLabRockies/R2X/issues/306)) ([62039c5](https://github.com/NatLabRockies/R2X/commit/62039c52552a725d9254697bfab916dbcd1f9e7d))
* ReEDS pumped hydro mapping and hydro operating costs ([#303](https://github.com/NatLabRockies/R2X/issues/303)) ([1ef5875](https://github.com/NatLabRockies/R2X/commit/1ef58758a720cdcdfb649899caf27b6854fd052e))
* ReEDS storage efficiency mapping in PLEXOS and Sienna ([#300](https://github.com/NatLabRockies/R2X/issues/300)) ([c4b12ae](https://github.com/NatLabRockies/R2X/commit/c4b12aef37c1450be177f41f3822493cbf2c43d6))
* ReEDS transmission mappings for Sienna and PLEXOS ([#298](https://github.com/NatLabRockies/R2X/issues/298)) ([27786c2](https://github.com/NatLabRockies/R2X/commit/27786c24ecdc6ad9aa4fbdbd7280f1e0683a2db1))
* remove capacity factor getter entry from r2p translations ([#285](https://github.com/NatLabRockies/R2X/issues/285)) ([d083095](https://github.com/NatLabRockies/R2X/commit/d083095940e9b37d39be510a718a377df73a1b93))
* resolve r2p load participation factor for region/nodes ([#282](https://github.com/NatLabRockies/R2X/issues/282)) ([051fc89](https://github.com/NatLabRockies/R2X/commit/051fc89bbb8ed478faabd92a6affc5106f3a08bc))
* Translate smr and smr_ccs correctly in PLEXOS and Sienna ([#296](https://github.com/NatLabRockies/R2X/issues/296)) ([265a308](https://github.com/NatLabRockies/R2X/commit/265a308274926441dc5f3994e7f8c2a0084c27bb))
* update wheel charging for lines params ([#309](https://github.com/NatLabRockies/R2X/issues/309)) ([334f408](https://github.com/NatLabRockies/R2X/commit/334f40871dc04dffc88002e1a9f8c290b21683c8))


### Build

* **deps-dev:** bump prek from 0.4.3 to 0.4.5 ([#280](https://github.com/NatLabRockies/R2X/issues/280)) ([7d19ed6](https://github.com/NatLabRockies/R2X/commit/7d19ed636f02eec3d12511068f51a5afa2d3951e))
* **deps-dev:** bump ruff from 0.6.9 to 0.15.17 ([#279](https://github.com/NatLabRockies/R2X/issues/279)) ([3b39b1b](https://github.com/NatLabRockies/R2X/commit/3b39b1b0f49a1b2cd944ab329eab6be156ea33c4))
* **deps:** bump actions/checkout from 6.0.3 to 7.0.1 ([#291](https://github.com/NatLabRockies/R2X/issues/291)) ([8126f95](https://github.com/NatLabRockies/R2X/commit/8126f95c9cb14a811f2847a99b3b40c1919a52f7))
* **deps:** bump actions/labeler from 6.1.0 to 7.0.0 ([#293](https://github.com/NatLabRockies/R2X/issues/293)) ([3629589](https://github.com/NatLabRockies/R2X/commit/3629589b9ea7896aa71657ebd36021cc1b839ffc))
* **deps:** bump astral-sh/setup-uv from 8.2.0 to 9.0.0 ([#290](https://github.com/NatLabRockies/R2X/issues/290)) ([9aa13e2](https://github.com/NatLabRockies/R2X/commit/9aa13e2b5963cd0ed4b6beb84f0397f61a0052f3))
* **deps:** bump pypa/gh-action-pypi-publish from 1.14.0 to 1.14.2 ([#310](https://github.com/NatLabRockies/R2X/issues/310)) ([9986d1c](https://github.com/NatLabRockies/R2X/commit/9986d1c9498eed8c1ed87cd489a220f2b0bc5ef4))

## [2.1.0](https://github.com/NatLabRockies/R2X/compare/r2x-v2.0.0...r2x-v2.1.0) (2026-06-22)


### Features

* add new types of loads for reeds to plexos translations ([#256](https://github.com/NatLabRockies/R2X/issues/256)) ([cba09db](https://github.com/NatLabRockies/R2X/commit/cba09db148e7c2b6211d8f0e13840ab7d84d2a7c))
* update codebase for all translation to handle EI system and recent cross changes ([#277](https://github.com/NatLabRockies/R2X/issues/277)) ([863cbea](https://github.com/NatLabRockies/R2X/commit/863cbea973d749c3ac4857a8c9d776062040bd06))
* update logic for general EI translation approach ([#255](https://github.com/NatLabRockies/R2X/issues/255)) ([649eba0](https://github.com/NatLabRockies/R2X/commit/649eba01b9051e175260a124f52a3e9788f4830d))


### Bug Fixes

* add release skipping for existing version ([d9caa29](https://github.com/NatLabRockies/R2X/commit/d9caa2983178792cd63d162ba2d34e4f6555e1e5))
* resolve reeds translation issues and update to latest code base ([#266](https://github.com/NatLabRockies/R2X/issues/266)) ([28addb2](https://github.com/NatLabRockies/R2X/commit/28addb2aec553303a0bb62f3872f2af01c00c387))
* resolve reserve association issues and handle code base with recent r2x-reeds and r2x-sienna updates. ([#274](https://github.com/NatLabRockies/R2X/issues/274)) ([6d30202](https://github.com/NatLabRockies/R2X/commit/6d3020279356ec343ca089df75cc05d91362d7ef))


### Documentation

* add documentation for workflow and data conversion ([#268](https://github.com/NatLabRockies/R2X/issues/268)) ([7929d05](https://github.com/NatLabRockies/R2X/commit/7929d05e3b59ca962d83b2ae51dd421ec4324ede))


### Build

* **deps-dev:** bump furo from 2025.9.25 to 2025.12.19 ([#264](https://github.com/NatLabRockies/R2X/issues/264)) ([713265c](https://github.com/NatLabRockies/R2X/commit/713265cd956f4dc661769ccc98762f285d260dbc))
* **deps-dev:** bump prek from 0.3.13 to 0.4.3 ([#269](https://github.com/NatLabRockies/R2X/issues/269)) ([9dedc99](https://github.com/NatLabRockies/R2X/commit/9dedc99fc412e926709da04ebdb9d1894d57506c))
* **deps-dev:** bump prek from 0.3.8 to 0.3.13 ([#259](https://github.com/NatLabRockies/R2X/issues/259)) ([40d52ff](https://github.com/NatLabRockies/R2X/commit/40d52ff8105ca6c8b7eb71757b9377a09cf7e318))
* **deps-dev:** bump pytest-cov from 5.0.0 to 7.1.0 ([#258](https://github.com/NatLabRockies/R2X/issues/258)) ([052fa2f](https://github.com/NatLabRockies/R2X/commit/052fa2f0d7e1648362748de5c37ea7e5973cc99b))
* **deps:** bump actions/checkout from 6.0.2 to 6.0.3 ([#270](https://github.com/NatLabRockies/R2X/issues/270)) ([a533401](https://github.com/NatLabRockies/R2X/commit/a533401a21e6b1d0e46b5e93961bbef6e838d69e))
* **deps:** bump actions/labeler from 6.0.1 to 6.1.0 ([#257](https://github.com/NatLabRockies/R2X/issues/257)) ([77f1e15](https://github.com/NatLabRockies/R2X/commit/77f1e15f26f6aa32c5bb846603373c52325d18dc))
* **deps:** bump actions/upload-artifact from 7.0.0 to 7.0.1 ([#252](https://github.com/NatLabRockies/R2X/issues/252)) ([c0e59ad](https://github.com/NatLabRockies/R2X/commit/c0e59ad5b86800566a16015ee75b39a59236fb1f))
* **deps:** bump astral-sh/setup-uv from 8.0.0 to 8.1.0 ([#253](https://github.com/NatLabRockies/R2X/issues/253)) ([f9e8423](https://github.com/NatLabRockies/R2X/commit/f9e842342f51f5a58b3a607cd7147c42862e51f2))
* **deps:** bump astral-sh/setup-uv from 8.1.0 to 8.2.0 ([#275](https://github.com/NatLabRockies/R2X/issues/275)) ([1000aca](https://github.com/NatLabRockies/R2X/commit/1000aca7e305436b987dbbfd50a7b996b731d827))
* **deps:** bump codecov/codecov-action from 6.0.0 to 7.0.0 ([#276](https://github.com/NatLabRockies/R2X/issues/276)) ([211f8d6](https://github.com/NatLabRockies/R2X/commit/211f8d62567f80a7f26dd2191bc663d6aec2db63))
* **deps:** bump googleapis/release-please-action from 4.4.0 to 5.0.0 ([#254](https://github.com/NatLabRockies/R2X/issues/254)) ([f8230da](https://github.com/NatLabRockies/R2X/commit/f8230da1a006e3084d2fc679becf70f3ba238a02))
* **deps:** bump peaceiris/actions-gh-pages from 4.0.0 to 4.1.0 ([#263](https://github.com/NatLabRockies/R2X/issues/263)) ([5e34e9b](https://github.com/NatLabRockies/R2X/commit/5e34e9b05796002c0f8439db41fa56e095726259))

## [2.0.0](https://github.com/NatLabRockies/R2X/compare/r2x-v1.2.0...r2x-v2.0.0) (2026-04-08)


### ⚠ BREAKING CHANGES

* Replace monolithic parser/exporter with plugin architecture.    - Introduce R2X Plugin Management System with discoverable plugin configs    - Restructure into four independent packages under packages/: r2x-reeds-to-sienna,  r2x-reeds-to-plexos, r2x-sienna-to-plexos, r2x-plexos-to-sienna    - Extract parsing/exporting into separate model plugins, translations are now pure  mapping logic    - Overhaul CI/CD with per-package release-please, dependabot, auto-labeler, and commit  linting    - Add taplo (TOML linting), ty (type checking), and updated pre-commit hooks    - Expand test coverage across all translation packages (getters, rules, utilities)    - Fix min stable level zeroing, duplicated arcs, time series store, and template  injection bugs    - Fix smoke test to build all workspace packages locally for dependency resolution    - Rewrite documentation to match new framework style and update README

### Features

* add check_solve_year method and add it to reeds parser test ([#158](https://github.com/NatLabRockies/R2X/issues/158)) ([366d7c4](https://github.com/NatLabRockies/R2X/commit/366d7c4054b7664c3cd6f16da8f307abd5b76c9d))
* Add compatibility with more operational cost representation on Plexos ([#40](https://github.com/NatLabRockies/R2X/issues/40)) ([77dfceb](https://github.com/NatLabRockies/R2X/commit/77dfcebb008e5ea0f62b09d3d9ec41638bbc5598))
* Add functions to convert recf.h5 to new hdf5 format from ReEDS ([#115](https://github.com/NatLabRockies/R2X/issues/115)) ([cd0863e](https://github.com/NatLabRockies/R2X/commit/cd0863e607a7d2702d00808d51b8a2ae85147c49))
* Add hurdle rate plugin for ReEDS2Plexos ([#60](https://github.com/NatLabRockies/R2X/issues/60)) ([c0d28f6](https://github.com/NatLabRockies/R2X/commit/c0d28f6a71e83d628a11a2c2466f95d77e793f4d))
* Add new function that creates an instance of a model with the option to skip validation ([#110](https://github.com/NatLabRockies/R2X/issues/110)) ([dab93ff](https://github.com/NatLabRockies/R2X/commit/dab93fffe116ae69143069260dc3f017b7a8e78a))
* Add ReEDS parser to the public version and some Plexos exporter fixes ([#43](https://github.com/NatLabRockies/R2X/issues/43)) ([d1a61f0](https://github.com/NatLabRockies/R2X/commit/d1a61f0c7fb214b475f9a577246fa9860614a80f))
* Adding `smr` technology from ReEDS. ([#197](https://github.com/NatLabRockies/R2X/issues/197)) ([0f938e3](https://github.com/NatLabRockies/R2X/commit/0f938e3cde0595198ba9d17549846d89e9f60551))
* Adding cambium and electrolyzer plugin ([#135](https://github.com/NatLabRockies/R2X/issues/135)) ([966e5ac](https://github.com/NatLabRockies/R2X/commit/966e5ac2c7e16937a18b2df7c958c7e67322e4b6))
* Adding new CLI entrypoints and better handling of scenarios ([#94](https://github.com/NatLabRockies/R2X/issues/94)) ([45cda9b](https://github.com/NatLabRockies/R2X/commit/45cda9bdb24b478243d031cc7af059d76dabd3d7))
* Adding updated version of timeseries exporter and dispatch methods to get year from different models ([#125](https://github.com/NatLabRockies/R2X/issues/125)) ([b3d4b3d](https://github.com/NatLabRockies/R2X/commit/b3d4b3d25ddd52bd95f1c410a34076b3997e09d8))
* Cost Function definition and export fixes ([#24](https://github.com/NatLabRockies/R2X/issues/24)) ([eec9cb6](https://github.com/NatLabRockies/R2X/commit/eec9cb6beb204828224454d98818d4b79a3efc62))
* export fuel curves for plexos ([#77](https://github.com/NatLabRockies/R2X/issues/77)) ([bd651e4](https://github.com/NatLabRockies/R2X/commit/bd651e47b2b5bc3e3254deaa29bbdb61a3b747f8))
* First draft of ThermalMultiStart struct ([#148](https://github.com/NatLabRockies/R2X/issues/148)) ([81dda11](https://github.com/NatLabRockies/R2X/commit/81dda111331fdd148e1b37cc7acc8ddbfbeaa249))
* Implements ValueCurves & Improve Prime Mover and Fuel Type Mapping ([#12](https://github.com/NatLabRockies/R2X/issues/12)) ([fcc37c0](https://github.com/NatLabRockies/R2X/commit/fcc37c09dfcdff1e7160ec9264af2be1212be091))
* improve imports fuel costs ([#13](https://github.com/NatLabRockies/R2X/issues/13)) ([c169f1b](https://github.com/NatLabRockies/R2X/commit/c169f1bda29686a7a0725bddf7b74ba08285f4e6))
* **models:** Updating PHES to reflect latest version of PSY. ([#144](https://github.com/NatLabRockies/R2X/issues/144)) ([46ac96e](https://github.com/NatLabRockies/R2X/commit/46ac96e576b1d970419a44263c45700117584a7e))
* Multiple updates to the Plexos parser ([#47](https://github.com/NatLabRockies/R2X/issues/47)) ([bf284f2](https://github.com/NatLabRockies/R2X/commit/bf284f2afa808266ecd10452a3d7c2e445946ae8))
* New emission_cap plugin that sets a custom constraint for Plexos output model. ([#57](https://github.com/NatLabRockies/R2X/issues/57)) ([9114586](https://github.com/NatLabRockies/R2X/commit/9114586e50ec47841e6033aaa692049c5af1d837))
* **plexos:** Adding parsing of `year,month,day` files from plexos ([#175](https://github.com/NatLabRockies/R2X/issues/175)) ([1af4b33](https://github.com/NatLabRockies/R2X/commit/1af4b33f0ba37e10fb9fb4d725577c5636c83f3e))
* **plexos:** plexos parser xml ([#93](https://github.com/NatLabRockies/R2X/issues/93)) ([835e904](https://github.com/NatLabRockies/R2X/commit/835e90442feae85474658b7f89548f800f1e5f53))
* **plugins:** Adding CCS plugin for ReDS and Plexos translation ([#95](https://github.com/NatLabRockies/R2X/issues/95)) ([73087e2](https://github.com/NatLabRockies/R2X/commit/73087e2feb9d2fc8c4c05a6a9a63093be4b9ce43))
* Update issue templates ([ece260b](https://github.com/NatLabRockies/R2X/commit/ece260b5f7afd8b7ed5308a1d9f51f4785ee720a))
* Update runner to UV ([#80](https://github.com/NatLabRockies/R2X/issues/80)) ([03c5e05](https://github.com/NatLabRockies/R2X/commit/03c5e05a56f3cba240e71a7688acd01569ae39a4))
* v2.0.0 ([#187](https://github.com/NatLabRockies/R2X/issues/187)) ([161bcc9](https://github.com/NatLabRockies/R2X/commit/161bcc92a0baea9b6c70afde8be9f188931fc7eb))


### Bug Fixes

* Add correct sorting for plexos files with TS_NYMDH and caching better the data files. ([#152](https://github.com/NatLabRockies/R2X/issues/152)) ([196f0d9](https://github.com/NatLabRockies/R2X/commit/196f0d99d50cc7d28616374221033bf990e534cc))
* Add special handling for load.h5 on ReEDS. ([#149](https://github.com/NatLabRockies/R2X/issues/149)) ([5701526](https://github.com/NatLabRockies/R2X/commit/5701526fa6fcae6b9fd93bd5fc5e71251280e0ba))
* Added correct unit validation for `FuelPrice` ([#86](https://github.com/NatLabRockies/R2X/issues/86)) ([1f4f0b1](https://github.com/NatLabRockies/R2X/commit/1f4f0b122a7cc164b0f5787fbd8c27b64f9b42d7)), closes [#83](https://github.com/NatLabRockies/R2X/issues/83)
* Adding capability to filter by weather year instead of indexing ([#160](https://github.com/NatLabRockies/R2X/issues/160)) ([e70f2e0](https://github.com/NatLabRockies/R2X/commit/e70f2e08090367b99b85554a579c89cda8f6c93f))
* Adding datetime fix for h5files ([#174](https://github.com/NatLabRockies/R2X/issues/174)) ([9199cf3](https://github.com/NatLabRockies/R2X/commit/9199cf3150de702bd83dfcc99d5e19e9047f92ee))
* Adding missing exports from models ([#154](https://github.com/NatLabRockies/R2X/issues/154)) ([2b67581](https://github.com/NatLabRockies/R2X/commit/2b67581384d057da268c61ca0b9c7e67dc8a5db4))
* Cambium fixes and upgrader fixes ([#119](https://github.com/NatLabRockies/R2X/issues/119)) ([f926bb4](https://github.com/NatLabRockies/R2X/commit/f926bb4aabc42b0cb6185a8af0c90ae24ab4a3eb))
* change co2_cap column name to tonne_per_year ([#138](https://github.com/NatLabRockies/R2X/issues/138)) ([553570a](https://github.com/NatLabRockies/R2X/commit/553570a8abfdb715f5ce5b35c8e60486d2436f2d))
* Changed `BaseUnit` and description for `fixed` field for `ThermalGenerationCost` ([#79](https://github.com/NatLabRockies/R2X/issues/79)) ([d2a2140](https://github.com/NatLabRockies/R2X/commit/d2a21403b69111311fc010c0042d2e0f9bf9695f)), closes [#76](https://github.com/NatLabRockies/R2X/issues/76)
* Changing time series name for Regulation reserves ([#145](https://github.com/NatLabRockies/R2X/issues/145)) ([b0efb89](https://github.com/NatLabRockies/R2X/commit/b0efb89c65947d6d284fb8adaa16acbd662e862f))
* Cleaning configuration file for plexos and adding more testing ([#11](https://github.com/NatLabRockies/R2X/issues/11)) ([dee6edc](https://github.com/NatLabRockies/R2X/commit/dee6edc71d10b2fe54fc07d1c9daeaad57d4ba4a))
* Compatibility fixes for standard scenarios ([#62](https://github.com/NatLabRockies/R2X/issues/62)) ([fc505d2](https://github.com/NatLabRockies/R2X/commit/fc505d2d616175c8c7dade0a540275d934668894))
* Correct parsing of TS_NMDH for plexos parser ([#100](https://github.com/NatLabRockies/R2X/issues/100)) ([8fd1a9c](https://github.com/NatLabRockies/R2X/commit/8fd1a9c1947f1ef2f41598e824a04c22a24f5253))
* Correctly assign `output_active_power_limits` ([#59](https://github.com/NatLabRockies/R2X/issues/59)) ([cc76cf2](https://github.com/NatLabRockies/R2X/commit/cc76cf20179089f86b69c9687a648de6e5a5c4c1)), closes [#58](https://github.com/NatLabRockies/R2X/issues/58)
* **docs:** Update README.md ([249ab1b](https://github.com/NatLabRockies/R2X/commit/249ab1b814601315fc67acdf3fbd3f53e077b96f))
* Enable round trip from plexos ([#128](https://github.com/NatLabRockies/R2X/issues/128)) ([a16ea32](https://github.com/NatLabRockies/R2X/commit/a16ea32bae8d88052bf2ee23ec8811379f53ef6f))
* **enums:** Uppercase all enums to be compliant with other languages. ([#29](https://github.com/NatLabRockies/R2X/issues/29)) ([98c2a60](https://github.com/NatLabRockies/R2X/commit/98c2a60c25d5599b50f5d351c180b0c9a54d8370)), closes [#17](https://github.com/NatLabRockies/R2X/issues/17)
* hmap_myr.csv and can_imports_quarter_frac.csv for ReEDS compatibility ([#151](https://github.com/NatLabRockies/R2X/issues/151)) ([c85fd06](https://github.com/NatLabRockies/R2X/commit/c85fd06444c9917584d58df678725ab0d360e346))
* Improve PSY compatibility and incorporate changes to infrasys and data modeling ([#112](https://github.com/NatLabRockies/R2X/issues/112)) ([8a61169](https://github.com/NatLabRockies/R2X/commit/8a61169694d54a27e1717c7e7ee13ada6073a868))
* Infrasys json serialization and compatibiility fixes ([#106](https://github.com/NatLabRockies/R2X/issues/106)) ([40137fd](https://github.com/NatLabRockies/R2X/commit/40137fdb1ba32b7e5eaac9323f76328028e4af2e))
* Make ReEDS parser compatible with new cost functions ([#44](https://github.com/NatLabRockies/R2X/issues/44)) ([0e09279](https://github.com/NatLabRockies/R2X/commit/0e092791ab97688a18fdf5ade175f2536dd3603a))
* **plexos_export:** Added `coalduns` mapping to ReEDS and adding line flow exporter ([#55](https://github.com/NatLabRockies/R2X/issues/55)) ([b8cc616](https://github.com/NatLabRockies/R2X/commit/b8cc616f20ba268588c371943936619a94d722e5))
* **plexos:** Ext data export, Variable defaults, and Data File Scenario Filtering ([#38](https://github.com/NatLabRockies/R2X/issues/38)) ([e963011](https://github.com/NatLabRockies/R2X/commit/e9630115d58040c9c9aca6d28c3ca2c4205ead48))
* **plexos:** Fix Rating and Availability Logic ([#8](https://github.com/NatLabRockies/R2X/issues/8)) ([2658b67](https://github.com/NatLabRockies/R2X/commit/2658b67496f27b2a7c82f918f92a39f5bca04e25))
* ReEDS compatibility changes ([#114](https://github.com/NatLabRockies/R2X/issues/114)) ([b0ef7de](https://github.com/NatLabRockies/R2X/commit/b0ef7deb7f357eaf7593d6898bef12a85603c9e8))
* **reeds:** Adding more technologies and better logging for renewable profile. ([#157](https://github.com/NatLabRockies/R2X/issues/157)) ([708a9d5](https://github.com/NatLabRockies/R2X/commit/708a9d54c0466bd9c27c4cb4ce3ea863e82e9c35))
* **reeds:** Adding new reeds_tech `coal-new_coal-ccs_mod` ([#156](https://github.com/NatLabRockies/R2X/issues/156)) ([a73bc7e](https://github.com/NatLabRockies/R2X/commit/a73bc7ea0b7b223605d2dad89ec523d431760375))
* **reeds:** Correct upgrader function for load.h5 ([#143](https://github.com/NatLabRockies/R2X/issues/143)) ([e962dec](https://github.com/NatLabRockies/R2X/commit/e962decd81393ce17fa22d44db98176816b9b8d4))
* Removing old reference to named tuples and core packages and improving upgrader. ([#170](https://github.com/NatLabRockies/R2X/issues/170)) ([b93efad](https://github.com/NatLabRockies/R2X/commit/b93efad4817bcdc589e1aab5193b5722bab913c2))
* Reverting file name to use the seasons instead of quarters ([#155](https://github.com/NatLabRockies/R2X/issues/155)) ([339ec9a](https://github.com/NatLabRockies/R2X/commit/339ec9a8188631330791221fd34dd815fb859677))
* Sienna exporter incompatibility when starting from ReEDS ([#108](https://github.com/NatLabRockies/R2X/issues/108)) ([05befac](https://github.com/NatLabRockies/R2X/commit/05befac53d12c46ea69a3de5690022bb32c92626))
* update file name for planned outages from ReEDS ([#49](https://github.com/NatLabRockies/R2X/issues/49)) ([a07253e](https://github.com/NatLabRockies/R2X/commit/a07253e53fcdc3be5dcf9a82030c11d87d6ba047))
* Update link on README ([e02aca5](https://github.com/NatLabRockies/R2X/commit/e02aca556683b0bf93f3ac0fb005a576088962cf))
* Updating codebase to match internal ([#16](https://github.com/NatLabRockies/R2X/issues/16)) ([cd4d606](https://github.com/NatLabRockies/R2X/commit/cd4d6061112c834e5fc0a93bb5b083ddc7ac164b))
* variable scenario filtering, and availability TS multiplier ([#91](https://github.com/NatLabRockies/R2X/issues/91)) ([0b37690](https://github.com/NatLabRockies/R2X/commit/0b37690f941cc831c12a14565c1e735dafd0f898))


### Documentation

* Adding first version of documentation ([#42](https://github.com/NatLabRockies/R2X/issues/42)) ([d893a6a](https://github.com/NatLabRockies/R2X/commit/d893a6a5ff36fbe65e1246207c16c363a6f7f8e3))
* Remove missing link for image ([#196](https://github.com/NatLabRockies/R2X/issues/196)) ([baea8a1](https://github.com/NatLabRockies/R2X/commit/baea8a13d05e0e1e34ddd0a81661395447a19054))
* Removing references to other repo. ([9910834](https://github.com/NatLabRockies/R2X/commit/99108340d6203854f47f938a51699b24d7aea213))
* Update README.md ([ac9971c](https://github.com/NatLabRockies/R2X/commit/ac9971c7e22bf6358958114e79b787359a6c21a9))


### CI/CD

* **actions:** Added GitHub actions to the repo ([#6](https://github.com/NatLabRockies/R2X/issues/6)) ([eec81bb](https://github.com/NatLabRockies/R2X/commit/eec81bbbab3306b5335a656c1374452f9d54098f))
* Add capability to run the CI manually ([2332c31](https://github.com/NatLabRockies/R2X/commit/2332c31c2e527b611bde76f86f5e67cb5ed495e9))
* Add codecoverage ([eec2c24](https://github.com/NatLabRockies/R2X/commit/eec2c24c3d5e4c11dfea500b62b80aa15a25863b))
* Adding action on push to main ([a524c6e](https://github.com/NatLabRockies/R2X/commit/a524c6ee3d6f3de80becefc471647b66e011b6db))
* Adding new way of making releases ([#140](https://github.com/NatLabRockies/R2X/issues/140)) ([14d7359](https://github.com/NatLabRockies/R2X/commit/14d7359807796037d4a5c8f89547ecaf1b078ea0))
* Adding publish to pypy ([6dae411](https://github.com/NatLabRockies/R2X/commit/6dae4116d4bd5a192291c28eba6e623c3d91e2c4))


### Build

* **deps:** bump actions/upload-artifact from 4.6.2 to 7.0.0 ([#249](https://github.com/NatLabRockies/R2X/issues/249)) ([4eb4301](https://github.com/NatLabRockies/R2X/commit/4eb4301e5aa07b1e8db9d6f8e1fe00d2e3b4068c))
* **deps:** bump astral-sh/setup-uv from 7.6.0 to 8.0.0 ([#247](https://github.com/NatLabRockies/R2X/issues/247)) ([d8f3cdc](https://github.com/NatLabRockies/R2X/commit/d8f3cdce3509becb7520d6cbdbecd589257ed97d))
* **deps:** bump codecov/codecov-action from 5.5.4 to 6.0.0 ([#248](https://github.com/NatLabRockies/R2X/issues/248)) ([1b7acb5](https://github.com/NatLabRockies/R2X/commit/1b7acb5cf79d75c2d774162a8cb3f62ac265f294))
* **deps:** bump pypa/gh-action-pypi-publish from 1.13.0 to 1.14.0 ([#250](https://github.com/NatLabRockies/R2X/issues/250)) ([bb1fc94](https://github.com/NatLabRockies/R2X/commit/bb1fc9469a673df094c8fdaeb4b3a44f9b66b9e7))


### Tests

* Added PJM test system and fixed enum representation to be just string. ([#21](https://github.com/NatLabRockies/R2X/issues/21)) ([1277159](https://github.com/NatLabRockies/R2X/commit/12771599973c9849256359c33b034854567dbcaf))
* **codecov:** Adding codecov file ([#92](https://github.com/NatLabRockies/R2X/issues/92)) ([959ef4d](https://github.com/NatLabRockies/R2X/commit/959ef4d003d6bdfd6aa583e8615f8dab6b758d3d))
