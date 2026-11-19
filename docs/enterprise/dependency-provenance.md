# Dependency provenance inventory

Observed November 18, 2026 from declared requirements, the existing backend
environment and frontend package-lock.json on main 29346fb. No package installed.
Metadata is evidence to review against the actual release artifact. It is not
a complete SBOM or vulnerability clearance. ML/agent distributions absent from
the backend environment require separate inventory.

## Direct Python declarations

| Manifest | Declared package/version | Observed backend version | License metadata |
| --- | --- | --- | --- |
| agents/requirements-dev.txt | [pytest==9.1.1](https://pypi.org/project/pytest/) | 9.1.1 | MIT |
| agents/requirements.txt | [openai-agents==0.22.2](https://pypi.org/project/openai-agents/) | Not installed here | Not inventoried in backend environment |
| agents/requirements.txt | [python-dotenv==1.2.3](https://pypi.org/project/python-dotenv/) | 1.2.3 | BSD-3-Clause |
| agents/requirements.txt | [langgraph==1.2.12](https://pypi.org/project/langgraph/) | Not installed here | Not inventoried in backend environment |
| agents/requirements.txt | [langchain-ollama==1.1.0](https://pypi.org/project/langchain-ollama/) | Not installed here | Not inventoried in backend environment |
| agents/requirements.txt | [langchain-core==1.6.4](https://pypi.org/project/langchain-core/) | Not installed here | Not inventoried in backend environment |
| agents/requirements.txt | [httpx==0.28.1](https://pypi.org/project/httpx/) | 0.28.1 | BSD-3-Clause |
| agents/requirements.txt | [fastapi==0.141.1](https://pypi.org/project/fastapi/) | 0.141.1 | MIT |
| agents/requirements.txt | [uvicorn==0.52.4](https://pypi.org/project/uvicorn/) | 0.52.4 | BSD-3-Clause |
| backend/requirements-dev.txt | [pytest==9.1.1](https://pypi.org/project/pytest/) | 9.1.1 | MIT |
| backend/requirements.txt | [fastapi==0.141.1](https://pypi.org/project/fastapi/) | 0.141.1 | MIT |
| backend/requirements.txt | [uvicorn==0.52.4](https://pypi.org/project/uvicorn/) | 0.52.4 | BSD-3-Clause |
| backend/requirements.txt | [sqlalchemy==2.0.52](https://pypi.org/project/sqlalchemy/) | 2.0.52 | MIT |
| backend/requirements.txt | [psycopg[binary]==3.3.5](https://pypi.org/project/psycopg/) | 3.3.5 | LGPL-3.0-only |
| backend/requirements.txt | [pydantic-settings==2.15.0](https://pypi.org/project/pydantic-settings/) | 2.15.0 | MIT |
| backend/requirements.txt | [alembic==1.20.0](https://pypi.org/project/alembic/) | 1.20.0 | MIT |
| backend/requirements.txt | [PyJWT[crypto]==2.15.1](https://pypi.org/project/PyJWT/) | 2.15.1 | MIT |
| backend/requirements.txt | [httpx==0.28.1](https://pypi.org/project/httpx/) | 0.28.1 | BSD-3-Clause |
| ml/requirements-dev.txt | [matplotlib==3.11.2](https://pypi.org/project/matplotlib/) | Not installed here | Not inventoried in backend environment |
| ml/requirements-dev.txt | [seaborn==0.13.2](https://pypi.org/project/seaborn/) | Not installed here | Not inventoried in backend environment |
| ml/requirements-dev.txt | [jupyterlab==4.6.3](https://pypi.org/project/jupyterlab/) | Not installed here | Not inventoried in backend environment |
| ml/requirements-dev.txt | [ipykernel==7.3.0](https://pypi.org/project/ipykernel/) | Not installed here | Not inventoried in backend environment |
| ml/requirements-dev.txt | [ruff==0.16.7](https://pypi.org/project/ruff/) | Not installed here | Not inventoried in backend environment |
| ml/requirements.txt | [numpy==2.5.3](https://pypi.org/project/numpy/) | Not installed here | Not inventoried in backend environment |
| ml/requirements.txt | [pandas==3.0.5](https://pypi.org/project/pandas/) | Not installed here | Not inventoried in backend environment |
| ml/requirements.txt | [scikit-learn==1.9.1](https://pypi.org/project/scikit-learn/) | Not installed here | Not inventoried in backend environment |
| ml/requirements.txt | [joblib==1.6.0](https://pypi.org/project/joblib/) | Not installed here | Not inventoried in backend environment |

## Partial installed backend dependency inventory

Follows installed distribution Requires-Dist for backend direct requirements,
excluding environment-marker-disabled optional dependencies. Extra-specific
dependencies are not fully resolved by this metadata traversal. The crypto and
binary packages named below are supplemented explicitly; this remains a partial
inventory rather than a release SBOM. Binary/system
libraries require artifact-level SBOM review.

| Package | Installed version | License metadata |
| --- | --- | --- |
| [pydantic-settings](https://pypi.org/project/pydantic-settings/2.15.0/) | 2.15.0 | MIT |
| [typing-inspection](https://pypi.org/project/typing-inspection/0.4.4/) | 0.4.4 | MIT |
| [typing_extensions](https://pypi.org/project/typing_extensions/4.16.0/) | 4.16.0 | PSF-2.0 |
| [python-dotenv](https://pypi.org/project/python-dotenv/1.2.3/) | 1.2.3 | BSD-3-Clause |
| [pydantic](https://pypi.org/project/pydantic/2.13.5/) | 2.13.5 | MIT |
| [pydantic_core](https://pypi.org/project/pydantic_core/2.46.5/) | 2.46.5 | MIT |
| [annotated-types](https://pypi.org/project/annotated-types/0.8.0/) | 0.8.0 | MIT |
| [fastapi](https://pypi.org/project/fastapi/0.141.1/) | 0.141.1 | MIT |
| [annotated-doc](https://pypi.org/project/annotated-doc/0.0.5/) | 0.0.5 | MIT |
| [starlette](https://pypi.org/project/starlette/1.6.0/) | 1.6.0 | BSD-3-Clause |
| [anyio](https://pypi.org/project/anyio/4.15.1/) | 4.15.1 | MIT |
| [idna](https://pypi.org/project/idna/3.19/) | 3.19 | BSD-3-Clause |
| [alembic](https://pypi.org/project/alembic/1.20.0/) | 1.20.0 | MIT |
| [Mako](https://pypi.org/project/Mako/1.4.1/) | 1.4.1 | MIT |
| [MarkupSafe](https://pypi.org/project/MarkupSafe/3.0.3/) | 3.0.3 | BSD-3-Clause |
| [SQLAlchemy](https://pypi.org/project/SQLAlchemy/2.0.52/) | 2.0.52 | MIT |
| [greenlet](https://pypi.org/project/greenlet/3.5.5/) | 3.5.5 | MIT AND PSF-2.0 |
| [pytest](https://pypi.org/project/pytest/9.1.1/) | 9.1.1 | MIT |
| [Pygments](https://pypi.org/project/Pygments/2.21.0/) | 2.21.0 | BSD-2-Clause |
| [pluggy](https://pypi.org/project/pluggy/1.6.0/) | 1.6.0 | MIT |
| [packaging](https://pypi.org/project/packaging/26.3/) | 26.3 | Apache-2.0 OR BSD-2-Clause |
| [iniconfig](https://pypi.org/project/iniconfig/2.3.0/) | 2.3.0 | MIT |
| [httpx](https://pypi.org/project/httpx/0.28.1/) | 0.28.1 | BSD-3-Clause |
| [httpcore](https://pypi.org/project/httpcore/1.0.9/) | 1.0.9 | BSD-3-Clause |
| [h11](https://pypi.org/project/h11/0.16.0/) | 0.16.0 | MIT |
| [certifi](https://pypi.org/project/certifi/2026.7.22/) | 2026.7.22 | MPL-2.0 |
| [psycopg](https://pypi.org/project/psycopg/3.3.5/) | 3.3.5 | LGPL-3.0-only |
| [uvicorn](https://pypi.org/project/uvicorn/0.52.4/) | 0.52.4 | BSD-3-Clause |
| [click](https://pypi.org/project/click/8.5.0/) | 8.5.0 | BSD-3-Clause |
| [PyJWT](https://pypi.org/project/PyJWT/2.15.1/) | 2.15.1 | MIT |

## Explicit crypto/binary package observations

| Package | Installed version | License metadata |
| --- | --- | --- |
| [cryptography](https://pypi.org/project/cryptography/50.0.2/) | 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| [psycopg-binary](https://pypi.org/project/psycopg-binary/3.3.5/) | 3.3.5 | LGPL-3.0-only |
| [cffi](https://pypi.org/project/cffi/2.1.1/) | 2.1.1 | MIT-0 |
| [pycparser](https://pypi.org/project/pycparser/3.11/) | 3.11 | BSD-3-Clause |

## Frontend locked packages

All 352 package entries have declared license metadata. Source URLs below come
from the lockfile. Integrity presence is recorded; package bytes were not
redownloaded or independently verified during this audit.

| Lockfile entry | Version | License | Resolved source | Integrity present |
| --- | --- | --- | --- | --- |
| node_modules/@adobe/css-tools | 4.5.0 | MIT | https://registry.npmjs.org/@adobe/css-tools/-/css-tools-4.5.0.tgz | Yes |
| node_modules/@asamuzakjp/css-color | 5.1.11 | MIT | https://registry.npmjs.org/@asamuzakjp/css-color/-/css-color-5.1.11.tgz | Yes |
| node_modules/@asamuzakjp/dom-selector | 7.1.1 | MIT | https://registry.npmjs.org/@asamuzakjp/dom-selector/-/dom-selector-7.1.1.tgz | Yes |
| node_modules/@asamuzakjp/generational-cache | 1.0.1 | MIT | https://registry.npmjs.org/@asamuzakjp/generational-cache/-/generational-cache-1.0.1.tgz | Yes |
| node_modules/@asamuzakjp/nwsapi | 2.3.9 | MIT | https://registry.npmjs.org/@asamuzakjp/nwsapi/-/nwsapi-2.3.9.tgz | Yes |
| node_modules/@axe-core/playwright | 4.13.0 | MPL-2.0 | https://registry.npmjs.org/@axe-core/playwright/-/playwright-4.13.0.tgz | Yes |
| node_modules/@babel/code-frame | 7.29.7 | MIT | https://registry.npmjs.org/@babel/code-frame/-/code-frame-7.29.7.tgz | Yes |
| node_modules/@babel/compat-data | 7.29.7 | MIT | https://registry.npmjs.org/@babel/compat-data/-/compat-data-7.29.7.tgz | Yes |
| node_modules/@babel/core | 7.29.7 | MIT | https://registry.npmjs.org/@babel/core/-/core-7.29.7.tgz | Yes |
| node_modules/@babel/generator | 7.29.8 | MIT | https://registry.npmjs.org/@babel/generator/-/generator-7.29.8.tgz | Yes |
| node_modules/@babel/helper-compilation-targets | 7.29.7 | MIT | https://registry.npmjs.org/@babel/helper-compilation-targets/-/helper-compilation-targets-7.29.7.tgz | Yes |
| node_modules/@babel/helper-globals | 7.29.7 | MIT | https://registry.npmjs.org/@babel/helper-globals/-/helper-globals-7.29.7.tgz | Yes |
| node_modules/@babel/helper-module-imports | 7.29.7 | MIT | https://registry.npmjs.org/@babel/helper-module-imports/-/helper-module-imports-7.29.7.tgz | Yes |
| node_modules/@babel/helper-module-transforms | 7.29.7 | MIT | https://registry.npmjs.org/@babel/helper-module-transforms/-/helper-module-transforms-7.29.7.tgz | Yes |
| node_modules/@babel/helper-string-parser | 7.29.7 | MIT | https://registry.npmjs.org/@babel/helper-string-parser/-/helper-string-parser-7.29.7.tgz | Yes |
| node_modules/@babel/helper-validator-identifier | 7.29.7 | MIT | https://registry.npmjs.org/@babel/helper-validator-identifier/-/helper-validator-identifier-7.29.7.tgz | Yes |
| node_modules/@babel/helper-validator-option | 7.29.7 | MIT | https://registry.npmjs.org/@babel/helper-validator-option/-/helper-validator-option-7.29.7.tgz | Yes |
| node_modules/@babel/helpers | 7.29.7 | MIT | https://registry.npmjs.org/@babel/helpers/-/helpers-7.29.7.tgz | Yes |
| node_modules/@babel/parser | 7.29.9 | MIT | https://registry.npmjs.org/@babel/parser/-/parser-7.29.9.tgz | Yes |
| node_modules/@babel/runtime | 7.29.7 | MIT | https://registry.npmjs.org/@babel/runtime/-/runtime-7.29.7.tgz | Yes |
| node_modules/@babel/template | 7.29.7 | MIT | https://registry.npmjs.org/@babel/template/-/template-7.29.7.tgz | Yes |
| node_modules/@babel/traverse | 7.29.8 | MIT | https://registry.npmjs.org/@babel/traverse/-/traverse-7.29.8.tgz | Yes |
| node_modules/@babel/types | 7.29.8 | MIT | https://registry.npmjs.org/@babel/types/-/types-7.29.8.tgz | Yes |
| node_modules/@bramus/specificity | 2.4.2 | MIT | https://registry.npmjs.org/@bramus/specificity/-/specificity-2.4.2.tgz | Yes |
| node_modules/@cacheable/memory | 2.2.0 | MIT | https://registry.npmjs.org/@cacheable/memory/-/memory-2.2.0.tgz | Yes |
| node_modules/@cacheable/utils | 2.5.0 | MIT | https://registry.npmjs.org/@cacheable/utils/-/utils-2.5.0.tgz | Yes |
| node_modules/@csstools/color-helpers | 6.1.1 | MIT-0 | https://registry.npmjs.org/@csstools/color-helpers/-/color-helpers-6.1.1.tgz | Yes |
| node_modules/@csstools/css-calc | 3.4.0 | MIT | https://registry.npmjs.org/@csstools/css-calc/-/css-calc-3.4.0.tgz | Yes |
| node_modules/@csstools/css-color-parser | 4.2.3 | MIT | https://registry.npmjs.org/@csstools/css-color-parser/-/css-color-parser-4.2.3.tgz | Yes |
| node_modules/@csstools/css-parser-algorithms | 4.0.0 | MIT | https://registry.npmjs.org/@csstools/css-parser-algorithms/-/css-parser-algorithms-4.0.0.tgz | Yes |
| node_modules/@csstools/css-syntax-patches-for-csstree | 1.1.14 | MIT-0 | https://registry.npmjs.org/@csstools/css-syntax-patches-for-csstree/-/css-syntax-patches-for-csstree-1.1.14.tgz | Yes |
| node_modules/@csstools/css-tokenizer | 4.0.1 | MIT | https://registry.npmjs.org/@csstools/css-tokenizer/-/css-tokenizer-4.0.1.tgz | Yes |
| node_modules/@eslint-community/eslint-utils | 4.10.1 | MIT | https://registry.npmjs.org/@eslint-community/eslint-utils/-/eslint-utils-4.10.1.tgz | Yes |
| node_modules/@eslint-community/eslint-utils/node_modules/eslint-visitor-keys | 3.4.3 | Apache-2.0 | https://registry.npmjs.org/eslint-visitor-keys/-/eslint-visitor-keys-3.4.3.tgz | Yes |
| node_modules/@eslint-community/regexpp | 4.12.2 | MIT | https://registry.npmjs.org/@eslint-community/regexpp/-/regexpp-4.12.2.tgz | Yes |
| node_modules/@eslint/config-array | 0.23.5 | Apache-2.0 | https://registry.npmjs.org/@eslint/config-array/-/config-array-0.23.5.tgz | Yes |
| node_modules/@eslint/config-helpers | 0.7.0 | Apache-2.0 | https://registry.npmjs.org/@eslint/config-helpers/-/config-helpers-0.7.0.tgz | Yes |
| node_modules/@eslint/core | 1.2.1 | Apache-2.0 | https://registry.npmjs.org/@eslint/core/-/core-1.2.1.tgz | Yes |
| node_modules/@eslint/js | 10.0.1 | MIT | https://registry.npmjs.org/@eslint/js/-/js-10.0.1.tgz | Yes |
| node_modules/@eslint/object-schema | 3.0.5 | Apache-2.0 | https://registry.npmjs.org/@eslint/object-schema/-/object-schema-3.0.5.tgz | Yes |
| node_modules/@eslint/plugin-kit | 0.7.3 | Apache-2.0 | https://registry.npmjs.org/@eslint/plugin-kit/-/plugin-kit-0.7.3.tgz | Yes |
| node_modules/@exodus/bytes | 1.15.2 | MIT | https://registry.npmjs.org/@exodus/bytes/-/bytes-1.15.2.tgz | Yes |
| node_modules/@fontsource-variable/dm-sans | 5.3.0 | OFL-1.1 | https://registry.npmjs.org/@fontsource-variable/dm-sans/-/dm-sans-5.3.0.tgz | Yes |
| node_modules/@fontsource-variable/manrope | 5.3.0 | OFL-1.1 | https://registry.npmjs.org/@fontsource-variable/manrope/-/manrope-5.3.0.tgz | Yes |
| node_modules/@humanfs/core | 0.19.2 | Apache-2.0 | https://registry.npmjs.org/@humanfs/core/-/core-0.19.2.tgz | Yes |
| node_modules/@humanfs/node | 0.16.8 | Apache-2.0 | https://registry.npmjs.org/@humanfs/node/-/node-0.16.8.tgz | Yes |
| node_modules/@humanfs/types | 0.15.0 | Apache-2.0 | https://registry.npmjs.org/@humanfs/types/-/types-0.15.0.tgz | Yes |
| node_modules/@humanwhocodes/module-importer | 1.0.1 | Apache-2.0 | https://registry.npmjs.org/@humanwhocodes/module-importer/-/module-importer-1.0.1.tgz | Yes |
| node_modules/@humanwhocodes/retry | 0.4.3 | Apache-2.0 | https://registry.npmjs.org/@humanwhocodes/retry/-/retry-0.4.3.tgz | Yes |
| node_modules/@jridgewell/gen-mapping | 0.3.13 | MIT | https://registry.npmjs.org/@jridgewell/gen-mapping/-/gen-mapping-0.3.13.tgz | Yes |
| node_modules/@jridgewell/remapping | 2.3.5 | MIT | https://registry.npmjs.org/@jridgewell/remapping/-/remapping-2.3.5.tgz | Yes |
| node_modules/@jridgewell/resolve-uri | 3.1.2 | MIT | https://registry.npmjs.org/@jridgewell/resolve-uri/-/resolve-uri-3.1.2.tgz | Yes |
| node_modules/@jridgewell/sourcemap-codec | 1.6.0 | MIT | https://registry.npmjs.org/@jridgewell/sourcemap-codec/-/sourcemap-codec-1.6.0.tgz | Yes |
| node_modules/@jridgewell/trace-mapping | 0.3.31 | MIT | https://registry.npmjs.org/@jridgewell/trace-mapping/-/trace-mapping-0.3.31.tgz | Yes |
| node_modules/@keyv/bigmap | 1.3.1 | MIT | https://registry.npmjs.org/@keyv/bigmap/-/bigmap-1.3.1.tgz | Yes |
| node_modules/@keyv/serialize | 1.1.1 | MIT | https://registry.npmjs.org/@keyv/serialize/-/serialize-1.1.1.tgz | Yes |
| node_modules/@oxc-project/types | 0.150.0 | MIT | https://registry.npmjs.org/@oxc-project/types/-/types-0.150.0.tgz | Yes |
| node_modules/@playwright/test | 1.63.0 | Apache-2.0 | https://registry.npmjs.org/@playwright/test/-/test-1.63.0.tgz | Yes |
| node_modules/@reduxjs/toolkit | 2.12.0 | MIT | https://registry.npmjs.org/@reduxjs/toolkit/-/toolkit-2.12.0.tgz | Yes |
| node_modules/@rolldown/binding-android-arm-eabi | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-android-arm-eabi/-/binding-android-arm-eabi-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-android-arm64 | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-android-arm64/-/binding-android-arm64-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-darwin-arm64 | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-darwin-arm64/-/binding-darwin-arm64-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-darwin-x64 | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-darwin-x64/-/binding-darwin-x64-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-freebsd-x64 | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-freebsd-x64/-/binding-freebsd-x64-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-linux-arm-gnueabihf | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-linux-arm-gnueabihf/-/binding-linux-arm-gnueabihf-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-linux-arm64-gnu | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-linux-arm64-gnu/-/binding-linux-arm64-gnu-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-linux-arm64-musl | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-linux-arm64-musl/-/binding-linux-arm64-musl-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-linux-ppc64-gnu | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-linux-ppc64-gnu/-/binding-linux-ppc64-gnu-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-linux-s390x-gnu | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-linux-s390x-gnu/-/binding-linux-s390x-gnu-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-linux-x64-gnu | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-linux-x64-gnu/-/binding-linux-x64-gnu-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-linux-x64-musl | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-linux-x64-musl/-/binding-linux-x64-musl-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-openharmony-arm64 | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-openharmony-arm64/-/binding-openharmony-arm64-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-win32-arm64-msvc | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-win32-arm64-msvc/-/binding-win32-arm64-msvc-1.2.9.tgz | Yes |
| node_modules/@rolldown/binding-win32-x64-msvc | 1.2.9 | MIT | https://registry.npmjs.org/@rolldown/binding-win32-x64-msvc/-/binding-win32-x64-msvc-1.2.9.tgz | Yes |
| node_modules/@rolldown/pluginutils | 1.0.1 | MIT | https://registry.npmjs.org/@rolldown/pluginutils/-/pluginutils-1.0.1.tgz | Yes |
| node_modules/@standard-schema/spec | 1.1.0 | MIT | https://registry.npmjs.org/@standard-schema/spec/-/spec-1.1.0.tgz | Yes |
| node_modules/@standard-schema/utils | 0.3.0 | MIT | https://registry.npmjs.org/@standard-schema/utils/-/utils-0.3.0.tgz | Yes |
| node_modules/@tailwindcss/node | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/node/-/node-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/node/node_modules/magic-string | 1.4.5 | MIT | https://registry.npmjs.org/magic-string/-/magic-string-1.4.5.tgz | Yes |
| node_modules/@tailwindcss/oxide | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/oxide/-/oxide-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/oxide-android-arm64 | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/oxide-android-arm64/-/oxide-android-arm64-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/oxide-darwin-arm64 | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/oxide-darwin-arm64/-/oxide-darwin-arm64-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/oxide-darwin-x64 | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/oxide-darwin-x64/-/oxide-darwin-x64-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/oxide-freebsd-x64 | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/oxide-freebsd-x64/-/oxide-freebsd-x64-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/oxide-linux-arm-gnueabihf | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/oxide-linux-arm-gnueabihf/-/oxide-linux-arm-gnueabihf-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/oxide-linux-arm64-gnu | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/oxide-linux-arm64-gnu/-/oxide-linux-arm64-gnu-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/oxide-linux-arm64-musl | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/oxide-linux-arm64-musl/-/oxide-linux-arm64-musl-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/oxide-linux-x64-gnu | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/oxide-linux-x64-gnu/-/oxide-linux-x64-gnu-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/oxide-linux-x64-musl | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/oxide-linux-x64-musl/-/oxide-linux-x64-musl-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/oxide-wasm32-wasi | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/oxide-wasm32-wasi/-/oxide-wasm32-wasi-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/oxide-wasm32-wasi/node_modules/@emnapi/core | 1.11.3 | MIT |  | No |
| node_modules/@tailwindcss/oxide-wasm32-wasi/node_modules/@emnapi/runtime | 1.11.3 | MIT |  | No |
| node_modules/@tailwindcss/oxide-wasm32-wasi/node_modules/@emnapi/wasi-threads | 1.2.3 | MIT |  | No |
| node_modules/@tailwindcss/oxide-wasm32-wasi/node_modules/@napi-rs/wasm-runtime | 1.2.2 | MIT |  | No |
| node_modules/@tailwindcss/oxide-wasm32-wasi/node_modules/@tybys/wasm-util | 0.10.3 | MIT |  | No |
| node_modules/@tailwindcss/oxide-wasm32-wasi/node_modules/tslib | 2.8.1 | 0BSD |  | No |
| node_modules/@tailwindcss/oxide-win32-arm64-msvc | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/oxide-win32-arm64-msvc/-/oxide-win32-arm64-msvc-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/oxide-win32-x64-msvc | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/oxide-win32-x64-msvc/-/oxide-win32-x64-msvc-4.3.4.tgz | Yes |
| node_modules/@tailwindcss/vite | 4.3.4 | MIT | https://registry.npmjs.org/@tailwindcss/vite/-/vite-4.3.4.tgz | Yes |
| node_modules/@testing-library/dom | 10.4.2 | MIT | https://registry.npmjs.org/@testing-library/dom/-/dom-10.4.2.tgz | Yes |
| node_modules/@testing-library/jest-dom | 7.0.1 | MIT | https://registry.npmjs.org/@testing-library/jest-dom/-/jest-dom-7.0.1.tgz | Yes |
| node_modules/@testing-library/jest-dom/node_modules/dom-accessibility-api | 0.6.3 | MIT | https://registry.npmjs.org/dom-accessibility-api/-/dom-accessibility-api-0.6.3.tgz | Yes |
| node_modules/@testing-library/react | 16.3.3 | MIT | https://registry.npmjs.org/@testing-library/react/-/react-16.3.3.tgz | Yes |
| node_modules/@testing-library/user-event | 14.6.7 | MIT | https://registry.npmjs.org/@testing-library/user-event/-/user-event-14.6.7.tgz | Yes |
| node_modules/@types/aria-query | 5.0.4 | MIT | https://registry.npmjs.org/@types/aria-query/-/aria-query-5.0.4.tgz | Yes |
| node_modules/@types/chai | 5.2.3 | MIT | https://registry.npmjs.org/@types/chai/-/chai-5.2.3.tgz | Yes |
| node_modules/@types/d3-array | 3.2.2 | MIT | https://registry.npmjs.org/@types/d3-array/-/d3-array-3.2.2.tgz | Yes |
| node_modules/@types/d3-color | 3.1.3 | MIT | https://registry.npmjs.org/@types/d3-color/-/d3-color-3.1.3.tgz | Yes |
| node_modules/@types/d3-ease | 3.0.2 | MIT | https://registry.npmjs.org/@types/d3-ease/-/d3-ease-3.0.2.tgz | Yes |
| node_modules/@types/d3-interpolate | 3.0.4 | MIT | https://registry.npmjs.org/@types/d3-interpolate/-/d3-interpolate-3.0.4.tgz | Yes |
| node_modules/@types/d3-path | 3.1.1 | MIT | https://registry.npmjs.org/@types/d3-path/-/d3-path-3.1.1.tgz | Yes |
| node_modules/@types/d3-scale | 4.0.9 | MIT | https://registry.npmjs.org/@types/d3-scale/-/d3-scale-4.0.9.tgz | Yes |
| node_modules/@types/d3-shape | 3.2.0 | MIT | https://registry.npmjs.org/@types/d3-shape/-/d3-shape-3.2.0.tgz | Yes |
| node_modules/@types/d3-time | 3.0.4 | MIT | https://registry.npmjs.org/@types/d3-time/-/d3-time-3.0.4.tgz | Yes |
| node_modules/@types/d3-timer | 3.0.2 | MIT | https://registry.npmjs.org/@types/d3-timer/-/d3-timer-3.0.2.tgz | Yes |
| node_modules/@types/deep-eql | 4.0.2 | MIT | https://registry.npmjs.org/@types/deep-eql/-/deep-eql-4.0.2.tgz | Yes |
| node_modules/@types/esrecurse | 4.3.1 | MIT | https://registry.npmjs.org/@types/esrecurse/-/esrecurse-4.3.1.tgz | Yes |
| node_modules/@types/estree | 1.0.9 | MIT | https://registry.npmjs.org/@types/estree/-/estree-1.0.9.tgz | Yes |
| node_modules/@types/json-schema | 7.0.15 | MIT | https://registry.npmjs.org/@types/json-schema/-/json-schema-7.0.15.tgz | Yes |
| node_modules/@types/node | 26.6.2 | MIT | https://registry.npmjs.org/@types/node/-/node-26.6.2.tgz | Yes |
| node_modules/@types/react | 19.3.0 | MIT | https://registry.npmjs.org/@types/react/-/react-19.3.0.tgz | Yes |
| node_modules/@types/react-dom | 19.3.0 | MIT | https://registry.npmjs.org/@types/react-dom/-/react-dom-19.3.0.tgz | Yes |
| node_modules/@types/use-sync-external-store | 0.0.6 | MIT | https://registry.npmjs.org/@types/use-sync-external-store/-/use-sync-external-store-0.0.6.tgz | Yes |
| node_modules/@typescript-eslint/eslint-plugin | 8.70.1 | MIT | https://registry.npmjs.org/@typescript-eslint/eslint-plugin/-/eslint-plugin-8.70.1.tgz | Yes |
| node_modules/@typescript-eslint/eslint-plugin/node_modules/ignore | 7.0.9 | MIT | https://registry.npmjs.org/ignore/-/ignore-7.0.9.tgz | Yes |
| node_modules/@typescript-eslint/parser | 8.70.1 | MIT | https://registry.npmjs.org/@typescript-eslint/parser/-/parser-8.70.1.tgz | Yes |
| node_modules/@typescript-eslint/project-service | 8.70.1 | MIT | https://registry.npmjs.org/@typescript-eslint/project-service/-/project-service-8.70.1.tgz | Yes |
| node_modules/@typescript-eslint/scope-manager | 8.70.1 | MIT | https://registry.npmjs.org/@typescript-eslint/scope-manager/-/scope-manager-8.70.1.tgz | Yes |
| node_modules/@typescript-eslint/tsconfig-utils | 8.70.1 | MIT | https://registry.npmjs.org/@typescript-eslint/tsconfig-utils/-/tsconfig-utils-8.70.1.tgz | Yes |
| node_modules/@typescript-eslint/type-utils | 8.70.1 | MIT | https://registry.npmjs.org/@typescript-eslint/type-utils/-/type-utils-8.70.1.tgz | Yes |
| node_modules/@typescript-eslint/types | 8.70.1 | MIT | https://registry.npmjs.org/@typescript-eslint/types/-/types-8.70.1.tgz | Yes |
| node_modules/@typescript-eslint/typescript-estree | 8.70.1 | MIT | https://registry.npmjs.org/@typescript-eslint/typescript-estree/-/typescript-estree-8.70.1.tgz | Yes |
| node_modules/@typescript-eslint/typescript-estree/node_modules/semver | 7.8.5 | ISC | https://registry.npmjs.org/semver/-/semver-7.8.5.tgz | Yes |
| node_modules/@typescript-eslint/utils | 8.70.1 | MIT | https://registry.npmjs.org/@typescript-eslint/utils/-/utils-8.70.1.tgz | Yes |
| node_modules/@typescript-eslint/visitor-keys | 8.70.1 | MIT | https://registry.npmjs.org/@typescript-eslint/visitor-keys/-/visitor-keys-8.70.1.tgz | Yes |
| node_modules/@vitejs/plugin-react | 6.1.1 | MIT | https://registry.npmjs.org/@vitejs/plugin-react/-/plugin-react-6.1.1.tgz | Yes |
| node_modules/@vitest/expect | 4.1.11 | MIT | https://registry.npmjs.org/@vitest/expect/-/expect-4.1.11.tgz | Yes |
| node_modules/@vitest/mocker | 4.1.11 | MIT | https://registry.npmjs.org/@vitest/mocker/-/mocker-4.1.11.tgz | Yes |
| node_modules/@vitest/pretty-format | 4.1.11 | MIT | https://registry.npmjs.org/@vitest/pretty-format/-/pretty-format-4.1.11.tgz | Yes |
| node_modules/@vitest/runner | 4.1.11 | MIT | https://registry.npmjs.org/@vitest/runner/-/runner-4.1.11.tgz | Yes |
| node_modules/@vitest/snapshot | 4.1.11 | MIT | https://registry.npmjs.org/@vitest/snapshot/-/snapshot-4.1.11.tgz | Yes |
| node_modules/@vitest/spy | 4.1.11 | MIT | https://registry.npmjs.org/@vitest/spy/-/spy-4.1.11.tgz | Yes |
| node_modules/@vitest/utils | 4.1.11 | MIT | https://registry.npmjs.org/@vitest/utils/-/utils-4.1.11.tgz | Yes |
| node_modules/acorn | 8.18.0 | MIT | https://registry.npmjs.org/acorn/-/acorn-8.18.0.tgz | Yes |
| node_modules/acorn-jsx | 5.3.2 | MIT | https://registry.npmjs.org/acorn-jsx/-/acorn-jsx-5.3.2.tgz | Yes |
| node_modules/ajv | 6.15.0 | MIT | https://registry.npmjs.org/ajv/-/ajv-6.15.0.tgz | Yes |
| node_modules/ansi-regex | 5.0.1 | MIT | https://registry.npmjs.org/ansi-regex/-/ansi-regex-5.0.1.tgz | Yes |
| node_modules/ansi-styles | 5.2.0 | MIT | https://registry.npmjs.org/ansi-styles/-/ansi-styles-5.2.0.tgz | Yes |
| node_modules/aria-query | 5.3.0 | Apache-2.0 | https://registry.npmjs.org/aria-query/-/aria-query-5.3.0.tgz | Yes |
| node_modules/assertion-error | 2.0.1 | MIT | https://registry.npmjs.org/assertion-error/-/assertion-error-2.0.1.tgz | Yes |
| node_modules/axe-core | 4.13.0 | MPL-2.0 | https://registry.npmjs.org/axe-core/-/axe-core-4.13.0.tgz | Yes |
| node_modules/balanced-match | 4.0.4 | MIT | https://registry.npmjs.org/balanced-match/-/balanced-match-4.0.4.tgz | Yes |
| node_modules/baseline-browser-mapping | 2.11.25 | Apache-2.0 | https://registry.npmjs.org/baseline-browser-mapping/-/baseline-browser-mapping-2.11.25.tgz | Yes |
| node_modules/bidi-js | 1.1.0 | MIT | https://registry.npmjs.org/bidi-js/-/bidi-js-1.1.0.tgz | Yes |
| node_modules/brace-expansion | 5.0.12 | MIT | https://registry.npmjs.org/brace-expansion/-/brace-expansion-5.0.12.tgz | Yes |
| node_modules/browserslist | 4.29.0 | MIT | https://registry.npmjs.org/browserslist/-/browserslist-4.29.0.tgz | Yes |
| node_modules/cacheable | 2.5.0 | MIT | https://registry.npmjs.org/cacheable/-/cacheable-2.5.0.tgz | Yes |
| node_modules/caniuse-lite | 1.0.30001810 | CC-BY-4.0 | https://registry.npmjs.org/caniuse-lite/-/caniuse-lite-1.0.30001810.tgz | Yes |
| node_modules/chai | 6.2.2 | MIT | https://registry.npmjs.org/chai/-/chai-6.2.2.tgz | Yes |
| node_modules/clsx | 2.1.1 | MIT | https://registry.npmjs.org/clsx/-/clsx-2.1.1.tgz | Yes |
| node_modules/convert-source-map | 2.0.0 | MIT | https://registry.npmjs.org/convert-source-map/-/convert-source-map-2.0.0.tgz | Yes |
| node_modules/cookie | 1.1.1 | MIT | https://registry.npmjs.org/cookie/-/cookie-1.1.1.tgz | Yes |
| node_modules/cross-spawn | 7.0.6 | MIT | https://registry.npmjs.org/cross-spawn/-/cross-spawn-7.0.6.tgz | Yes |
| node_modules/css-tree | 3.2.1 | MIT | https://registry.npmjs.org/css-tree/-/css-tree-3.2.1.tgz | Yes |
| node_modules/css.escape | 1.5.1 | MIT | https://registry.npmjs.org/css.escape/-/css.escape-1.5.1.tgz | Yes |
| node_modules/csstype | 3.2.3 | MIT | https://registry.npmjs.org/csstype/-/csstype-3.2.3.tgz | Yes |
| node_modules/d3-array | 3.2.4 | ISC | https://registry.npmjs.org/d3-array/-/d3-array-3.2.4.tgz | Yes |
| node_modules/d3-color | 3.1.0 | ISC | https://registry.npmjs.org/d3-color/-/d3-color-3.1.0.tgz | Yes |
| node_modules/d3-ease | 3.0.1 | BSD-3-Clause | https://registry.npmjs.org/d3-ease/-/d3-ease-3.0.1.tgz | Yes |
| node_modules/d3-format | 3.1.2 | ISC | https://registry.npmjs.org/d3-format/-/d3-format-3.1.2.tgz | Yes |
| node_modules/d3-interpolate | 3.0.1 | ISC | https://registry.npmjs.org/d3-interpolate/-/d3-interpolate-3.0.1.tgz | Yes |
| node_modules/d3-path | 3.1.0 | ISC | https://registry.npmjs.org/d3-path/-/d3-path-3.1.0.tgz | Yes |
| node_modules/d3-scale | 4.0.2 | ISC | https://registry.npmjs.org/d3-scale/-/d3-scale-4.0.2.tgz | Yes |
| node_modules/d3-shape | 3.2.0 | ISC | https://registry.npmjs.org/d3-shape/-/d3-shape-3.2.0.tgz | Yes |
| node_modules/d3-time | 3.1.0 | ISC | https://registry.npmjs.org/d3-time/-/d3-time-3.1.0.tgz | Yes |
| node_modules/d3-time-format | 4.1.0 | ISC | https://registry.npmjs.org/d3-time-format/-/d3-time-format-4.1.0.tgz | Yes |
| node_modules/d3-timer | 3.0.1 | ISC | https://registry.npmjs.org/d3-timer/-/d3-timer-3.0.1.tgz | Yes |
| node_modules/data-urls | 7.0.0 | MIT | https://registry.npmjs.org/data-urls/-/data-urls-7.0.0.tgz | Yes |
| node_modules/debug | 4.4.3 | MIT | https://registry.npmjs.org/debug/-/debug-4.4.3.tgz | Yes |
| node_modules/decimal.js | 10.6.0 | MIT | https://registry.npmjs.org/decimal.js/-/decimal.js-10.6.0.tgz | Yes |
| node_modules/decimal.js-light | 2.5.1 | MIT | https://registry.npmjs.org/decimal.js-light/-/decimal.js-light-2.5.1.tgz | Yes |
| node_modules/deep-is | 0.1.4 | MIT | https://registry.npmjs.org/deep-is/-/deep-is-0.1.4.tgz | Yes |
| node_modules/dequal | 2.0.3 | MIT | https://registry.npmjs.org/dequal/-/dequal-2.0.3.tgz | Yes |
| node_modules/detect-libc | 2.1.2 | Apache-2.0 | https://registry.npmjs.org/detect-libc/-/detect-libc-2.1.2.tgz | Yes |
| node_modules/dom-accessibility-api | 0.5.16 | MIT | https://registry.npmjs.org/dom-accessibility-api/-/dom-accessibility-api-0.5.16.tgz | Yes |
| node_modules/electron-to-chromium | 1.5.434 | ISC | https://registry.npmjs.org/electron-to-chromium/-/electron-to-chromium-1.5.434.tgz | Yes |
| node_modules/enhanced-resolve | 5.26.1 | MIT | https://registry.npmjs.org/enhanced-resolve/-/enhanced-resolve-5.26.1.tgz | Yes |
| node_modules/entities | 8.1.0 | BSD-2-Clause | https://registry.npmjs.org/entities/-/entities-8.1.0.tgz | Yes |
| node_modules/es-module-lexer | 2.3.2 | MIT | https://registry.npmjs.org/es-module-lexer/-/es-module-lexer-2.3.2.tgz | Yes |
| node_modules/es-toolkit | 1.52.0 | MIT | https://registry.npmjs.org/es-toolkit/-/es-toolkit-1.52.0.tgz | Yes |
| node_modules/escalade | 3.2.0 | MIT | https://registry.npmjs.org/escalade/-/escalade-3.2.0.tgz | Yes |
| node_modules/escape-string-regexp | 4.0.0 | MIT | https://registry.npmjs.org/escape-string-regexp/-/escape-string-regexp-4.0.0.tgz | Yes |
| node_modules/eslint | 10.11.0 | MIT | https://registry.npmjs.org/eslint/-/eslint-10.11.0.tgz | Yes |
| node_modules/eslint-plugin-react-hooks | 7.1.1 | MIT | https://registry.npmjs.org/eslint-plugin-react-hooks/-/eslint-plugin-react-hooks-7.1.1.tgz | Yes |
| node_modules/eslint-plugin-react-refresh | 0.5.7 | MIT | https://registry.npmjs.org/eslint-plugin-react-refresh/-/eslint-plugin-react-refresh-0.5.7.tgz | Yes |
| node_modules/eslint-scope | 9.1.2 | BSD-2-Clause | https://registry.npmjs.org/eslint-scope/-/eslint-scope-9.1.2.tgz | Yes |
| node_modules/eslint-visitor-keys | 5.0.1 | Apache-2.0 | https://registry.npmjs.org/eslint-visitor-keys/-/eslint-visitor-keys-5.0.1.tgz | Yes |
| node_modules/espree | 11.2.0 | BSD-2-Clause | https://registry.npmjs.org/espree/-/espree-11.2.0.tgz | Yes |
| node_modules/esquery | 1.7.0 | BSD-3-Clause | https://registry.npmjs.org/esquery/-/esquery-1.7.0.tgz | Yes |
| node_modules/esrecurse | 4.3.0 | BSD-2-Clause | https://registry.npmjs.org/esrecurse/-/esrecurse-4.3.0.tgz | Yes |
| node_modules/estraverse | 5.3.0 | BSD-2-Clause | https://registry.npmjs.org/estraverse/-/estraverse-5.3.0.tgz | Yes |
| node_modules/estree-walker | 3.0.3 | MIT | https://registry.npmjs.org/estree-walker/-/estree-walker-3.0.3.tgz | Yes |
| node_modules/esutils | 2.0.3 | BSD-2-Clause | https://registry.npmjs.org/esutils/-/esutils-2.0.3.tgz | Yes |
| node_modules/eventemitter3 | 5.0.4 | MIT | https://registry.npmjs.org/eventemitter3/-/eventemitter3-5.0.4.tgz | Yes |
| node_modules/expect-type | 1.4.0 | Apache-2.0 | https://registry.npmjs.org/expect-type/-/expect-type-1.4.0.tgz | Yes |
| node_modules/fast-deep-equal | 3.1.3 | MIT | https://registry.npmjs.org/fast-deep-equal/-/fast-deep-equal-3.1.3.tgz | Yes |
| node_modules/fast-json-stable-stringify | 2.1.0 | MIT | https://registry.npmjs.org/fast-json-stable-stringify/-/fast-json-stable-stringify-2.1.0.tgz | Yes |
| node_modules/fast-levenshtein | 2.0.6 | MIT | https://registry.npmjs.org/fast-levenshtein/-/fast-levenshtein-2.0.6.tgz | Yes |
| node_modules/fdir | 6.5.0 | MIT | https://registry.npmjs.org/fdir/-/fdir-6.5.0.tgz | Yes |
| node_modules/file-entry-cache | 11.1.5 | MIT | https://registry.npmjs.org/file-entry-cache/-/file-entry-cache-11.1.5.tgz | Yes |
| node_modules/find-up | 5.0.0 | MIT | https://registry.npmjs.org/find-up/-/find-up-5.0.0.tgz | Yes |
| node_modules/flat-cache | 6.1.23 | MIT | https://registry.npmjs.org/flat-cache/-/flat-cache-6.1.23.tgz | Yes |
| node_modules/flatted | 3.4.4 | ISC | https://registry.npmjs.org/flatted/-/flatted-3.4.4.tgz | Yes |
| node_modules/fsevents | 2.3.3 | MIT | https://registry.npmjs.org/fsevents/-/fsevents-2.3.3.tgz | Yes |
| node_modules/gensync | 1.0.0-beta.2 | MIT | https://registry.npmjs.org/gensync/-/gensync-1.0.0-beta.2.tgz | Yes |
| node_modules/glob-parent | 6.0.2 | ISC | https://registry.npmjs.org/glob-parent/-/glob-parent-6.0.2.tgz | Yes |
| node_modules/globals | 17.12.0 | MIT | https://registry.npmjs.org/globals/-/globals-17.12.0.tgz | Yes |
| node_modules/graceful-fs | 4.2.11 | ISC | https://registry.npmjs.org/graceful-fs/-/graceful-fs-4.2.11.tgz | Yes |
| node_modules/gsap | 3.15.1 | Standard 'no charge' license: https://gsap.com/standard-license. | https://registry.npmjs.org/gsap/-/gsap-3.15.1.tgz | Yes |
| node_modules/hashery | 1.5.1 | MIT | https://registry.npmjs.org/hashery/-/hashery-1.5.1.tgz | Yes |
| node_modules/hermes-estree | 0.25.1 | MIT | https://registry.npmjs.org/hermes-estree/-/hermes-estree-0.25.1.tgz | Yes |
| node_modules/hermes-parser | 0.25.1 | MIT | https://registry.npmjs.org/hermes-parser/-/hermes-parser-0.25.1.tgz | Yes |
| node_modules/hookified | 1.15.1 | MIT | https://registry.npmjs.org/hookified/-/hookified-1.15.1.tgz | Yes |
| node_modules/html-encoding-sniffer | 6.0.0 | MIT | https://registry.npmjs.org/html-encoding-sniffer/-/html-encoding-sniffer-6.0.0.tgz | Yes |
| node_modules/ignore | 5.3.2 | MIT | https://registry.npmjs.org/ignore/-/ignore-5.3.2.tgz | Yes |
| node_modules/immer | 11.1.18 | MIT | https://registry.npmjs.org/immer/-/immer-11.1.18.tgz | Yes |
| node_modules/imurmurhash | 0.1.4 | MIT | https://registry.npmjs.org/imurmurhash/-/imurmurhash-0.1.4.tgz | Yes |
| node_modules/indent-string | 4.0.0 | MIT | https://registry.npmjs.org/indent-string/-/indent-string-4.0.0.tgz | Yes |
| node_modules/internmap | 2.0.3 | ISC | https://registry.npmjs.org/internmap/-/internmap-2.0.3.tgz | Yes |
| node_modules/is-extglob | 2.1.1 | MIT | https://registry.npmjs.org/is-extglob/-/is-extglob-2.1.1.tgz | Yes |
| node_modules/is-glob | 4.0.3 | MIT | https://registry.npmjs.org/is-glob/-/is-glob-4.0.3.tgz | Yes |
| node_modules/is-potential-custom-element-name | 1.0.1 | MIT | https://registry.npmjs.org/is-potential-custom-element-name/-/is-potential-custom-element-name-1.0.1.tgz | Yes |
| node_modules/isexe | 2.0.0 | ISC | https://registry.npmjs.org/isexe/-/isexe-2.0.0.tgz | Yes |
| node_modules/jiti | 2.7.0 | MIT | https://registry.npmjs.org/jiti/-/jiti-2.7.0.tgz | Yes |
| node_modules/jose | 6.2.15 | MIT | https://registry.npmjs.org/jose/-/jose-6.2.15.tgz | Yes |
| node_modules/js-tokens | 4.0.0 | MIT | https://registry.npmjs.org/js-tokens/-/js-tokens-4.0.0.tgz | Yes |
| node_modules/jsdom | 29.1.1 | MIT | https://registry.npmjs.org/jsdom/-/jsdom-29.1.1.tgz | Yes |
| node_modules/jsdom/node_modules/lru-cache | 11.5.3 | BlueOak-1.0.0 | https://registry.npmjs.org/lru-cache/-/lru-cache-11.5.3.tgz | Yes |
| node_modules/jsesc | 3.1.0 | MIT | https://registry.npmjs.org/jsesc/-/jsesc-3.1.0.tgz | Yes |
| node_modules/json-schema-traverse | 0.4.1 | MIT | https://registry.npmjs.org/json-schema-traverse/-/json-schema-traverse-0.4.1.tgz | Yes |
| node_modules/json-stable-stringify-without-jsonify | 1.0.1 | MIT | https://registry.npmjs.org/json-stable-stringify-without-jsonify/-/json-stable-stringify-without-jsonify-1.0.1.tgz | Yes |
| node_modules/json5 | 2.2.3 | MIT | https://registry.npmjs.org/json5/-/json5-2.2.3.tgz | Yes |
| node_modules/jwt-decode | 4.0.0 | MIT | https://registry.npmjs.org/jwt-decode/-/jwt-decode-4.0.0.tgz | Yes |
| node_modules/keyv | 5.6.0 | MIT | https://registry.npmjs.org/keyv/-/keyv-5.6.0.tgz | Yes |
| node_modules/levn | 0.4.1 | MIT | https://registry.npmjs.org/levn/-/levn-0.4.1.tgz | Yes |
| node_modules/lightningcss | 1.33.0 | MPL-2.0 | https://registry.npmjs.org/lightningcss/-/lightningcss-1.33.0.tgz | Yes |
| node_modules/lightningcss-android-arm64 | 1.33.0 | MPL-2.0 | https://registry.npmjs.org/lightningcss-android-arm64/-/lightningcss-android-arm64-1.33.0.tgz | Yes |
| node_modules/lightningcss-darwin-arm64 | 1.33.0 | MPL-2.0 | https://registry.npmjs.org/lightningcss-darwin-arm64/-/lightningcss-darwin-arm64-1.33.0.tgz | Yes |
| node_modules/lightningcss-darwin-x64 | 1.33.0 | MPL-2.0 | https://registry.npmjs.org/lightningcss-darwin-x64/-/lightningcss-darwin-x64-1.33.0.tgz | Yes |
| node_modules/lightningcss-freebsd-x64 | 1.33.0 | MPL-2.0 | https://registry.npmjs.org/lightningcss-freebsd-x64/-/lightningcss-freebsd-x64-1.33.0.tgz | Yes |
| node_modules/lightningcss-linux-arm-gnueabihf | 1.33.0 | MPL-2.0 | https://registry.npmjs.org/lightningcss-linux-arm-gnueabihf/-/lightningcss-linux-arm-gnueabihf-1.33.0.tgz | Yes |
| node_modules/lightningcss-linux-arm64-gnu | 1.33.0 | MPL-2.0 | https://registry.npmjs.org/lightningcss-linux-arm64-gnu/-/lightningcss-linux-arm64-gnu-1.33.0.tgz | Yes |
| node_modules/lightningcss-linux-arm64-musl | 1.33.0 | MPL-2.0 | https://registry.npmjs.org/lightningcss-linux-arm64-musl/-/lightningcss-linux-arm64-musl-1.33.0.tgz | Yes |
| node_modules/lightningcss-linux-x64-gnu | 1.33.0 | MPL-2.0 | https://registry.npmjs.org/lightningcss-linux-x64-gnu/-/lightningcss-linux-x64-gnu-1.33.0.tgz | Yes |
| node_modules/lightningcss-linux-x64-musl | 1.33.0 | MPL-2.0 | https://registry.npmjs.org/lightningcss-linux-x64-musl/-/lightningcss-linux-x64-musl-1.33.0.tgz | Yes |
| node_modules/lightningcss-win32-arm64-msvc | 1.33.0 | MPL-2.0 | https://registry.npmjs.org/lightningcss-win32-arm64-msvc/-/lightningcss-win32-arm64-msvc-1.33.0.tgz | Yes |
| node_modules/lightningcss-win32-x64-msvc | 1.33.0 | MPL-2.0 | https://registry.npmjs.org/lightningcss-win32-x64-msvc/-/lightningcss-win32-x64-msvc-1.33.0.tgz | Yes |
| node_modules/locate-path | 6.0.0 | MIT | https://registry.npmjs.org/locate-path/-/locate-path-6.0.0.tgz | Yes |
| node_modules/lru-cache | 5.1.1 | ISC | https://registry.npmjs.org/lru-cache/-/lru-cache-5.1.1.tgz | Yes |
| node_modules/lucide-react | 1.47.0 | ISC | https://registry.npmjs.org/lucide-react/-/lucide-react-1.47.0.tgz | Yes |
| node_modules/lz-string | 1.5.0 | MIT | https://registry.npmjs.org/lz-string/-/lz-string-1.5.0.tgz | Yes |
| node_modules/magic-string | 0.30.21 | MIT | https://registry.npmjs.org/magic-string/-/magic-string-0.30.21.tgz | Yes |
| node_modules/mdn-data | 2.27.1 | CC0-1.0 | https://registry.npmjs.org/mdn-data/-/mdn-data-2.27.1.tgz | Yes |
| node_modules/min-indent | 1.0.1 | MIT | https://registry.npmjs.org/min-indent/-/min-indent-1.0.1.tgz | Yes |
| node_modules/minimatch | 10.2.6 | BlueOak-1.0.0 | https://registry.npmjs.org/minimatch/-/minimatch-10.2.6.tgz | Yes |
| node_modules/ms | 2.1.3 | MIT | https://registry.npmjs.org/ms/-/ms-2.1.3.tgz | Yes |
| node_modules/nanoid | 3.3.19 | MIT | https://registry.npmjs.org/nanoid/-/nanoid-3.3.19.tgz | Yes |
| node_modules/natural-compare | 1.4.0 | MIT | https://registry.npmjs.org/natural-compare/-/natural-compare-1.4.0.tgz | Yes |
| node_modules/node-releases | 2.0.56 | MIT | https://registry.npmjs.org/node-releases/-/node-releases-2.0.56.tgz | Yes |
| node_modules/obug | 2.2.1 | MIT | https://registry.npmjs.org/obug/-/obug-2.2.1.tgz | Yes |
| node_modules/oidc-client-ts | 3.5.0 | Apache-2.0 | https://registry.npmjs.org/oidc-client-ts/-/oidc-client-ts-3.5.0.tgz | Yes |
| node_modules/optionator | 0.9.4 | MIT | https://registry.npmjs.org/optionator/-/optionator-0.9.4.tgz | Yes |
| node_modules/p-limit | 3.1.0 | MIT | https://registry.npmjs.org/p-limit/-/p-limit-3.1.0.tgz | Yes |
| node_modules/p-locate | 5.0.0 | MIT | https://registry.npmjs.org/p-locate/-/p-locate-5.0.0.tgz | Yes |
| node_modules/parse5 | 8.0.1 | MIT | https://registry.npmjs.org/parse5/-/parse5-8.0.1.tgz | Yes |
| node_modules/path-exists | 4.0.0 | MIT | https://registry.npmjs.org/path-exists/-/path-exists-4.0.0.tgz | Yes |
| node_modules/path-key | 3.1.1 | MIT | https://registry.npmjs.org/path-key/-/path-key-3.1.1.tgz | Yes |
| node_modules/pathe | 2.0.3 | MIT | https://registry.npmjs.org/pathe/-/pathe-2.0.3.tgz | Yes |
| node_modules/picocolors | 1.1.1 | ISC | https://registry.npmjs.org/picocolors/-/picocolors-1.1.1.tgz | Yes |
| node_modules/picomatch | 4.0.7 | MIT | https://registry.npmjs.org/picomatch/-/picomatch-4.0.7.tgz | Yes |
| node_modules/playwright | 1.63.0 | Apache-2.0 | https://registry.npmjs.org/playwright/-/playwright-1.63.0.tgz | Yes |
| node_modules/playwright-core | 1.63.0 | Apache-2.0 | https://registry.npmjs.org/playwright-core/-/playwright-core-1.63.0.tgz | Yes |
| node_modules/postcss | 8.5.28 | MIT | https://registry.npmjs.org/postcss/-/postcss-8.5.28.tgz | Yes |
| node_modules/prelude-ls | 1.2.1 | MIT | https://registry.npmjs.org/prelude-ls/-/prelude-ls-1.2.1.tgz | Yes |
| node_modules/prettier | 3.9.8 | MIT | https://registry.npmjs.org/prettier/-/prettier-3.9.8.tgz | Yes |
| node_modules/pretty-format | 27.5.1 | MIT | https://registry.npmjs.org/pretty-format/-/pretty-format-27.5.1.tgz | Yes |
| node_modules/pretty-format/node_modules/react-is | 17.0.2 | MIT | https://registry.npmjs.org/react-is/-/react-is-17.0.2.tgz | Yes |
| node_modules/punycode | 2.3.1 | MIT | https://registry.npmjs.org/punycode/-/punycode-2.3.1.tgz | Yes |
| node_modules/qified | 0.10.1 | MIT | https://registry.npmjs.org/qified/-/qified-0.10.1.tgz | Yes |
| node_modules/qified/node_modules/hookified | 2.2.0 | MIT | https://registry.npmjs.org/hookified/-/hookified-2.2.0.tgz | Yes |
| node_modules/react | 19.3.0 | MIT | https://registry.npmjs.org/react/-/react-19.3.0.tgz | Yes |
| node_modules/react-dom | 19.3.0 | MIT | https://registry.npmjs.org/react-dom/-/react-dom-19.3.0.tgz | Yes |
| node_modules/react-is | 19.3.0 | MIT | https://registry.npmjs.org/react-is/-/react-is-19.3.0.tgz | Yes |
| node_modules/react-redux | 9.3.0 | MIT | https://registry.npmjs.org/react-redux/-/react-redux-9.3.0.tgz | Yes |
| node_modules/react-router | 7.18.4 | MIT | https://registry.npmjs.org/react-router/-/react-router-7.18.4.tgz | Yes |
| node_modules/react-router-dom | 7.18.4 | MIT | https://registry.npmjs.org/react-router-dom/-/react-router-dom-7.18.4.tgz | Yes |
| node_modules/recharts | 3.10.1 | MIT | https://registry.npmjs.org/recharts/-/recharts-3.10.1.tgz | Yes |
| node_modules/redent | 3.0.0 | MIT | https://registry.npmjs.org/redent/-/redent-3.0.0.tgz | Yes |
| node_modules/redux | 5.0.1 | MIT | https://registry.npmjs.org/redux/-/redux-5.0.1.tgz | Yes |
| node_modules/redux-thunk | 3.1.0 | MIT | https://registry.npmjs.org/redux-thunk/-/redux-thunk-3.1.0.tgz | Yes |
| node_modules/require-from-string | 2.0.2 | MIT | https://registry.npmjs.org/require-from-string/-/require-from-string-2.0.2.tgz | Yes |
| node_modules/reselect | 5.2.0 | MIT | https://registry.npmjs.org/reselect/-/reselect-5.2.0.tgz | Yes |
| node_modules/rolldown | 1.2.9 | MIT | https://registry.npmjs.org/rolldown/-/rolldown-1.2.9.tgz | Yes |
| node_modules/saxes | 6.0.0 | ISC | https://registry.npmjs.org/saxes/-/saxes-6.0.0.tgz | Yes |
| node_modules/scheduler | 0.28.0 | MIT | https://registry.npmjs.org/scheduler/-/scheduler-0.28.0.tgz | Yes |
| node_modules/semver | 6.3.1 | ISC | https://registry.npmjs.org/semver/-/semver-6.3.1.tgz | Yes |
| node_modules/set-cookie-parser | 2.7.2 | MIT | https://registry.npmjs.org/set-cookie-parser/-/set-cookie-parser-2.7.2.tgz | Yes |
| node_modules/shebang-command | 2.0.0 | MIT | https://registry.npmjs.org/shebang-command/-/shebang-command-2.0.0.tgz | Yes |
| node_modules/shebang-regex | 3.0.0 | MIT | https://registry.npmjs.org/shebang-regex/-/shebang-regex-3.0.0.tgz | Yes |
| node_modules/siginfo | 2.0.0 | ISC | https://registry.npmjs.org/siginfo/-/siginfo-2.0.0.tgz | Yes |
| node_modules/source-map-js | 1.2.1 | BSD-3-Clause | https://registry.npmjs.org/source-map-js/-/source-map-js-1.2.1.tgz | Yes |
| node_modules/stackback | 0.0.2 | MIT | https://registry.npmjs.org/stackback/-/stackback-0.0.2.tgz | Yes |
| node_modules/std-env | 4.2.0 | MIT | https://registry.npmjs.org/std-env/-/std-env-4.2.0.tgz | Yes |
| node_modules/strip-indent | 3.0.0 | MIT | https://registry.npmjs.org/strip-indent/-/strip-indent-3.0.0.tgz | Yes |
| node_modules/symbol-tree | 3.2.4 | MIT | https://registry.npmjs.org/symbol-tree/-/symbol-tree-3.2.4.tgz | Yes |
| node_modules/tailwind-merge | 3.7.0 | MIT | https://registry.npmjs.org/tailwind-merge/-/tailwind-merge-3.7.0.tgz | Yes |
| node_modules/tailwindcss | 4.3.4 | MIT | https://registry.npmjs.org/tailwindcss/-/tailwindcss-4.3.4.tgz | Yes |
| node_modules/tapable | 2.3.3 | MIT | https://registry.npmjs.org/tapable/-/tapable-2.3.3.tgz | Yes |
| node_modules/tiny-invariant | 1.3.3 | MIT | https://registry.npmjs.org/tiny-invariant/-/tiny-invariant-1.3.3.tgz | Yes |
| node_modules/tinybench | 2.9.0 | MIT | https://registry.npmjs.org/tinybench/-/tinybench-2.9.0.tgz | Yes |
| node_modules/tinyexec | 1.3.1 | MIT | https://registry.npmjs.org/tinyexec/-/tinyexec-1.3.1.tgz | Yes |
| node_modules/tinyglobby | 0.2.17 | MIT | https://registry.npmjs.org/tinyglobby/-/tinyglobby-0.2.17.tgz | Yes |
| node_modules/tinyrainbow | 3.1.1 | MIT | https://registry.npmjs.org/tinyrainbow/-/tinyrainbow-3.1.1.tgz | Yes |
| node_modules/tldts | 7.4.14 | MIT | https://registry.npmjs.org/tldts/-/tldts-7.4.14.tgz | Yes |
| node_modules/tldts-core | 7.4.14 | MIT | https://registry.npmjs.org/tldts-core/-/tldts-core-7.4.14.tgz | Yes |
| node_modules/tough-cookie | 6.0.2 | BSD-3-Clause | https://registry.npmjs.org/tough-cookie/-/tough-cookie-6.0.2.tgz | Yes |
| node_modules/tr46 | 6.0.0 | MIT | https://registry.npmjs.org/tr46/-/tr46-6.0.0.tgz | Yes |
| node_modules/ts-api-utils | 2.5.0 | MIT | https://registry.npmjs.org/ts-api-utils/-/ts-api-utils-2.5.0.tgz | Yes |
| node_modules/type-check | 0.4.0 | MIT | https://registry.npmjs.org/type-check/-/type-check-0.4.0.tgz | Yes |
| node_modules/typescript | 6.0.3 | Apache-2.0 | https://registry.npmjs.org/typescript/-/typescript-6.0.3.tgz | Yes |
| node_modules/typescript-eslint | 8.70.1 | MIT | https://registry.npmjs.org/typescript-eslint/-/typescript-eslint-8.70.1.tgz | Yes |
| node_modules/undici | 7.29.1 | MIT | https://registry.npmjs.org/undici/-/undici-7.29.1.tgz | Yes |
| node_modules/undici-types | 8.9.0 | MIT | https://registry.npmjs.org/undici-types/-/undici-types-8.9.0.tgz | Yes |
| node_modules/update-browserslist-db | 1.3.3 | MIT | https://registry.npmjs.org/update-browserslist-db/-/update-browserslist-db-1.3.3.tgz | Yes |
| node_modules/uri-js | 4.4.1 | BSD-2-Clause | https://registry.npmjs.org/uri-js/-/uri-js-4.4.1.tgz | Yes |
| node_modules/use-sync-external-store | 1.7.0 | MIT | https://registry.npmjs.org/use-sync-external-store/-/use-sync-external-store-1.7.0.tgz | Yes |
| node_modules/victory-vendor | 37.3.6 | MIT AND ISC | https://registry.npmjs.org/victory-vendor/-/victory-vendor-37.3.6.tgz | Yes |
| node_modules/vite | 8.3.0 | MIT | https://registry.npmjs.org/vite/-/vite-8.3.0.tgz | Yes |
| node_modules/vitest | 4.1.11 | MIT | https://registry.npmjs.org/vitest/-/vitest-4.1.11.tgz | Yes |
| node_modules/w3c-xmlserializer | 5.0.0 | MIT | https://registry.npmjs.org/w3c-xmlserializer/-/w3c-xmlserializer-5.0.0.tgz | Yes |
| node_modules/webidl-conversions | 8.0.1 | BSD-2-Clause | https://registry.npmjs.org/webidl-conversions/-/webidl-conversions-8.0.1.tgz | Yes |
| node_modules/whatwg-mimetype | 5.0.0 | MIT | https://registry.npmjs.org/whatwg-mimetype/-/whatwg-mimetype-5.0.0.tgz | Yes |
| node_modules/whatwg-url | 16.0.1 | MIT | https://registry.npmjs.org/whatwg-url/-/whatwg-url-16.0.1.tgz | Yes |
| node_modules/which | 2.0.2 | ISC | https://registry.npmjs.org/which/-/which-2.0.2.tgz | Yes |
| node_modules/why-is-node-running | 2.3.0 | MIT | https://registry.npmjs.org/why-is-node-running/-/why-is-node-running-2.3.0.tgz | Yes |
| node_modules/word-wrap | 1.2.5 | MIT | https://registry.npmjs.org/word-wrap/-/word-wrap-1.2.5.tgz | Yes |
| node_modules/xml-name-validator | 5.0.0 | Apache-2.0 | https://registry.npmjs.org/xml-name-validator/-/xml-name-validator-5.0.0.tgz | Yes |
| node_modules/xmlchars | 2.2.0 | MIT | https://registry.npmjs.org/xmlchars/-/xmlchars-2.2.0.tgz | Yes |
| node_modules/yallist | 3.1.1 | ISC | https://registry.npmjs.org/yallist/-/yallist-3.1.1.tgz | Yes |
| node_modules/yocto-queue | 0.1.0 | MIT | https://registry.npmjs.org/yocto-queue/-/yocto-queue-0.1.0.tgz | Yes |
| node_modules/zod | 4.6.5 | MIT | https://registry.npmjs.org/zod/-/zod-4.6.5.tgz | Yes |
| node_modules/zod-validation-error | 4.0.2 | MIT | https://registry.npmjs.org/zod-validation-error/-/zod-validation-error-4.0.2.tgz | Yes |
