# Changelog

## [0.3.1](https://github.com/NatLabRockies/R2X/compare/r2x-reeds-to-plexos-v0.3.0...r2x-reeds-to-plexos-v0.3.1) (2026-12-19)


### Bug Fixes

* convert ReEDS fom costs to PLEXOS per-kW units ([#385](https://github.com/NatLabRockies/R2X/issues/385)) ([8533465](https://github.com/NatLabRockies/R2X/commit/8533465db9017c882360d1d553c8ae7c21826f52))
* preserve reserve memberships in ReEDS-to-PLEXOS translation ([#400](https://github.com/NatLabRockies/R2X/issues/400)) ([a053638](https://github.com/NatLabRockies/R2X/commit/a05363804d6ec79d67b146da31222dfd45ff863d))

## [0.3.0](https://github.com/NatLabRockies/R2X/compare/r2x-reeds-to-plexos-v0.2.1...r2x-reeds-to-plexos-v0.3.0) (2026-11-28)


### Features

* add can imports/exports generators and demand when enabled in reeds parser ([#351](https://github.com/NatLabRockies/R2X/issues/351)) ([0d131cd](https://github.com/NatLabRockies/R2X/commit/0d131cd3f3ba0afa458118512bbd0877dfd9ec35))
* Add opt-in PLEXOS Fuel objects in r2p translation with proper memberships ([#354](https://github.com/NatLabRockies/R2X/issues/354)) ([57448e7](https://github.com/NatLabRockies/R2X/commit/57448e7691da6f16deb2145aa4decfd1f7484fa1))
* enable can-imports translation if parser allows it ([#323](https://github.com/NatLabRockies/R2X/issues/323)) ([a5801e0](https://github.com/NatLabRockies/R2X/commit/a5801e0bba1d9bf32581227a49b644771ef6f4ab))
* **r2x-reeds-to-plexos:** fallback ramp rate for missing generators and correct translation units ([#361](https://github.com/NatLabRockies/R2X/issues/361)) ([4815cc7](https://github.com/NatLabRockies/R2X/commit/4815cc70d992b693714c8705b7c0acb6ee1926b1))


### Bug Fixes

* **reeds:** pin PCM startup contract and verify PLEXOS export ([#340](https://github.com/NatLabRockies/R2X/issues/340)) ([6a71770](https://github.com/NatLabRockies/R2X/commit/6a717708edbea0ee4bb29bd54a684df2ea37b822))
* resolve prek issues and min errors on reeds translation ([#319](https://github.com/NatLabRockies/R2X/issues/319)) ([bad738d](https://github.com/NatLabRockies/R2X/commit/bad738dbffe21fa329f2131d6ba103d4fff27d60))
* resolve r2x translations to match r2x-core updated codebase ([#357](https://github.com/NatLabRockies/R2X/issues/357)) ([b72e424](https://github.com/NatLabRockies/R2X/commit/b72e424f0db75773c0dfd9efb0a6fd6985772e76))
* update property fields and getters to match latest db components ([#329](https://github.com/NatLabRockies/R2X/issues/329)) ([f7cca87](https://github.com/NatLabRockies/R2X/commit/f7cca8710a71c4e18da93c055764f67e2f59fe6a))
* update ramp rates calculation to min divider MW ([#350](https://github.com/NatLabRockies/R2X/issues/350)) ([b39c243](https://github.com/NatLabRockies/R2X/commit/b39c24322fce1c168ec46f66dd2f8e7c0b5f2515))


### Documentation

* align central guides and workspace translator documentation ([#344](https://github.com/NatLabRockies/R2X/issues/344)) ([164dea0](https://github.com/NatLabRockies/R2X/commit/164dea0ccef556bba69c14327e9e11a1bc43f327))


### Build

* **deps-dev:** update uv-build requirement from &lt;0.9.0,&gt;=0.8.22 to &gt;=0.8.22,&lt;0.13.0 ([#317](https://github.com/NatLabRockies/R2X/issues/317)) ([1ef0210](https://github.com/NatLabRockies/R2X/commit/1ef021040d3eec65eb9ea8f42603395d767775c8))
* **deps:** require r2x-reeds &gt;=0.9.3,&lt;1.0.0 ([#341](https://github.com/NatLabRockies/R2X/issues/341)) ([6169078](https://github.com/NatLabRockies/R2X/commit/616907804e75778afc03740718a40c72c211f10a))

## [0.2.1](https://github.com/NatLabRockies/R2X/compare/r2x-reeds-to-plexos-v0.2.0...r2x-reeds-to-plexos-v0.2.1) (2026-08-13)


### Bug Fixes

* bump dependencies for correctly release on r2x ([#301](https://github.com/NatLabRockies/R2X/issues/301)) ([68aa5d6](https://github.com/NatLabRockies/R2X/commit/68aa5d6923cf0126b3d48e37ad6e7b36edda1ac4))
* mix fixes across packages based on recent runs and observations ([#289](https://github.com/NatLabRockies/R2X/issues/289)) ([8f1e6f5](https://github.com/NatLabRockies/R2X/commit/8f1e6f5e9157b65d7d7cf9577be6211c9632c756))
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

## [0.2.0](https://github.com/NatLabRockies/R2X/compare/r2x-reeds-to-plexos-v0.1.0...r2x-reeds-to-plexos-v0.2.0) (2026-06-22)


### Features

* add new types of loads for reeds to plexos translations ([#256](https://github.com/NatLabRockies/R2X/issues/256)) ([cba09db](https://github.com/NatLabRockies/R2X/commit/cba09db148e7c2b6211d8f0e13840ab7d84d2a7c))
* update codebase for all translation to handle EI system and recent cross changes ([#277](https://github.com/NatLabRockies/R2X/issues/277)) ([863cbea](https://github.com/NatLabRockies/R2X/commit/863cbea973d749c3ac4857a8c9d776062040bd06))

## 0.1.0 (2026-04-08)


### ⚠ BREAKING CHANGES

* Replace monolithic parser/exporter with plugin architecture.    - Introduce R2X Plugin Management System with discoverable plugin configs    - Restructure into four independent packages under packages/: r2x-reeds-to-sienna,  r2x-reeds-to-plexos, r2x-sienna-to-plexos, r2x-plexos-to-sienna    - Extract parsing/exporting into separate model plugins, translations are now pure  mapping logic    - Overhaul CI/CD with per-package release-please, dependabot, auto-labeler, and commit  linting    - Add taplo (TOML linting), ty (type checking), and updated pre-commit hooks    - Expand test coverage across all translation packages (getters, rules, utilities)    - Fix min stable level zeroing, duplicated arcs, time series store, and template  injection bugs    - Fix smoke test to build all workspace packages locally for dependency resolution    - Rewrite documentation to match new framework style and update README

### Features

* v2.0.0 ([#187](https://github.com/NatLabRockies/R2X/issues/187)) ([161bcc9](https://github.com/NatLabRockies/R2X/commit/161bcc92a0baea9b6c70afde8be9f188931fc7eb))
