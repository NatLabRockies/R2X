# Changelog

## [0.2.4](https://github.com/NatLabRockies/R2X/compare/r2x-plexos-to-sienna-v0.2.3...r2x-plexos-to-sienna-v0.2.4) (2026-12-30)


### Bug Fixes

* address commit property with corrected schema and description ([#386](https://github.com/NatLabRockies/R2X/issues/386)) ([cf9a9f4](https://github.com/NatLabRockies/R2X/commit/cf9a9f48a9820fcd9265ecf496d4270455cb272a))
* address name collisions on load components ([#388](https://github.com/NatLabRockies/R2X/issues/388)) ([b226f1e](https://github.com/NatLabRockies/R2X/commit/b226f1eda3067d9f6e3bf058274ccdd9f487366b))
* preserve region demand alongside node-level fixed loads ([#399](https://github.com/NatLabRockies/R2X/issues/399)) ([0ba08bb](https://github.com/NatLabRockies/R2X/commit/0ba08bb0ceb8d3370911b904ba2ed6a253be8799))
* resolve p2s translation issues on hydro ts and components ([#389](https://github.com/NatLabRockies/R2X/issues/389)) ([0dedd1c](https://github.com/NatLabRockies/R2X/commit/0dedd1cb917768264503e4a124b18ffd75bce60f))
* standardize PowerLoad units across R2X translators ([#402](https://github.com/NatLabRockies/R2X/issues/402)) ([a8ef350](https://github.com/NatLabRockies/R2X/commit/a8ef350e124278bc85978e03a4c2a6cf841366b6))
* transformer and line-property translation ([#395](https://github.com/NatLabRockies/R2X/issues/395)) ([281d14c](https://github.com/NatLabRockies/R2X/commit/281d14cbcc9f45a35fbfa0be8f2fc1c903b103b1))

## [0.2.3](https://github.com/NatLabRockies/R2X/compare/r2x-plexos-to-sienna-v0.2.2...r2x-plexos-to-sienna-v0.2.3) (2026-11-28)


### Bug Fixes

* address plexos to sienna remaining bugs on object and class translations ([#355](https://github.com/NatLabRockies/R2X/issues/355)) ([12296b5](https://github.com/NatLabRockies/R2X/commit/12296b5c16b5a48ae1e73e26764000110b41b0fe))
* address plexos-to-sienna rountrip issues for mixed components ([#371](https://github.com/NatLabRockies/R2X/issues/371)) ([f85c0b3](https://github.com/NatLabRockies/R2X/commit/f85c0b3631c11ce3519c8e6176ab6a9d2550a8e6))
* resolve r2x translations to match r2x-core updated codebase ([#357](https://github.com/NatLabRockies/R2X/issues/357)) ([b72e424](https://github.com/NatLabRockies/R2X/commit/b72e424f0db75773c0dfd9efb0a6fd6985772e76))


### Documentation

* align central guides and workspace translator documentation ([#344](https://github.com/NatLabRockies/R2X/issues/344)) ([164dea0](https://github.com/NatLabRockies/R2X/commit/164dea0ccef556bba69c14327e9e11a1bc43f327))

## [0.2.2](https://github.com/NatLabRockies/R2X/compare/r2x-plexos-to-sienna-v0.2.1...r2x-plexos-to-sienna-v0.2.2) (2026-10-15)


### Bug Fixes

* resolve prek issues and min errors on reeds translation ([#319](https://github.com/NatLabRockies/R2X/issues/319)) ([bad738d](https://github.com/NatLabRockies/R2X/commit/bad738dbffe21fa329f2131d6ba103d4fff27d60))
* update property fields and getters to match latest db components ([#329](https://github.com/NatLabRockies/R2X/issues/329)) ([f7cca87](https://github.com/NatLabRockies/R2X/commit/f7cca8710a71c4e18da93c055764f67e2f59fe6a))


### Build

* **deps-dev:** update uv-build requirement from &lt;0.9.0,&gt;=0.8.22 to &gt;=0.8.22,&lt;0.13.0 ([#317](https://github.com/NatLabRockies/R2X/issues/317)) ([1ef0210](https://github.com/NatLabRockies/R2X/commit/1ef021040d3eec65eb9ea8f42603395d767775c8))

## [0.2.1](https://github.com/NatLabRockies/R2X/compare/r2x-plexos-to-sienna-v0.2.0...r2x-plexos-to-sienna-v0.2.1) (2026-08-13)


### Bug Fixes

* bump dependencies for correctly release on r2x ([#301](https://github.com/NatLabRockies/R2X/issues/301)) ([68aa5d6](https://github.com/NatLabRockies/R2X/commit/68aa5d6923cf0126b3d48e37ad6e7b36edda1ac4))


### Build

* **deps-dev:** bump prek from 0.4.3 to 0.4.5 ([#280](https://github.com/NatLabRockies/R2X/issues/280)) ([7d19ed6](https://github.com/NatLabRockies/R2X/commit/7d19ed636f02eec3d12511068f51a5afa2d3951e))

## [0.2.0](https://github.com/NatLabRockies/R2X/compare/r2x-plexos-to-sienna-v0.1.0...r2x-plexos-to-sienna-v0.2.0) (2026-06-22)


### Features

* add new types of loads for reeds to plexos translations ([#256](https://github.com/NatLabRockies/R2X/issues/256)) ([cba09db](https://github.com/NatLabRockies/R2X/commit/cba09db148e7c2b6211d8f0e13840ab7d84d2a7c))
* update codebase for all translation to handle EI system and recent cross changes ([#277](https://github.com/NatLabRockies/R2X/issues/277)) ([863cbea](https://github.com/NatLabRockies/R2X/commit/863cbea973d749c3ac4857a8c9d776062040bd06))

## 0.1.0 (2026-04-08)


### ⚠ BREAKING CHANGES

* Replace monolithic parser/exporter with plugin architecture.    - Introduce R2X Plugin Management System with discoverable plugin configs    - Restructure into four independent packages under packages/: r2x-reeds-to-sienna,  r2x-reeds-to-plexos, r2x-sienna-to-plexos, r2x-plexos-to-sienna    - Extract parsing/exporting into separate model plugins, translations are now pure  mapping logic    - Overhaul CI/CD with per-package release-please, dependabot, auto-labeler, and commit  linting    - Add taplo (TOML linting), ty (type checking), and updated pre-commit hooks    - Expand test coverage across all translation packages (getters, rules, utilities)    - Fix min stable level zeroing, duplicated arcs, time series store, and template  injection bugs    - Fix smoke test to build all workspace packages locally for dependency resolution    - Rewrite documentation to match new framework style and update README

### Features

* v2.0.0 ([#187](https://github.com/NatLabRockies/R2X/issues/187)) ([161bcc9](https://github.com/NatLabRockies/R2X/commit/161bcc92a0baea9b6c70afde8be9f188931fc7eb))
