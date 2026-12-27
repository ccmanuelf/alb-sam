# ALB-SAM

Line balancing and capacity from an operation sequence: takt, stations, people, machines and output.
The app is being built in pieces, in the order the build plan sets. So far: the reader for the shared sequence file,
and the screen that loads a sequence file saved by the Sequence builder, keeps it in a local database as it came and
shows its steps, read only. A file the reader refuses is turned away with one line for each problem, naming the step.
For an opened sequence, a scenario of shift, breaks, planned downtime, demand and planned efficiency (85% unless
changed, the line losses beyond the personal, fatigue and delay allowances) gives takt (available time ÷ demand) and the
target cycle line (takt × planned efficiency), on a chart that shades the band between them as planned losses, not
spare time, with the math shown step by step. A scenario with no available time or no demand is refused before any
division, naming the input, and a blank is never read as 0. Scenarios are not saved. Stations and the balance come
next.
The Guide button in the app bar opens the User Guide, in English and Spanish: one section per feature, with its
formulas and worked examples, each with its source. What it will do, and how it is checked, is in [`SPEC.md`](SPEC.md).

## The sequence file

The [Sequence builder](https://github.com/ccmanuelf/sequence-builder) owns the sequence file format. This
repository keeps an exact copy of it:

- `format/` holds the schema and the example files, the same files as the Sequence builder's.
- `backend/app/sequence_file.py` reads and checks a file, the same code as the Sequence builder's.
- `format/CHECKSUMS.sha256` lists those files. A test checks the files against the list, and in CI a second
  test checks the list against the Sequence builder's list on its `main` branch.

To take a format change, copy `format/` (with its `CHECKSUMS.sha256`) and `backend/app/sequence_file.py` from
the Sequence builder, and copy its `backend/tests/test_sequence_file.py` too, keeping this repository's two
assertion messages that point to the Sequence builder. The values in `format/examples/` are made up to show the
format; none of them was measured.

## Install, run and test

You need Node.js at a version `frontend/package.json` allows, Python 3.13 and uv.

```bash
cd backend
uv venv .venv
uv pip install --python .venv/bin/python --require-hashes -r requirements-dev.txt
.venv/bin/python -m pytest

cd ../frontend
npm ci
npm run test:browser-install
npm run typecheck
npm test
npm run test:e2e
```

To run the copy check too, set `OWNER_CHECKSUMS_URL` before `pytest`, as `.github/workflows/checks.yml` does.

To run the app, build the page and start the backend, then open http://127.0.0.1:8721:

```bash
cd frontend
npm run build
npm run backend
```

The loaded sequences live in `backend/data/alb-sam.db`, on your machine only; set `ALB_SAM_DB` to keep the file
elsewhere. `npm run test:e2e` builds the page and starts the real backend itself, with an empty database of its own, so
stop your own backend first. The two ports
are set in `.env.example`: copy it to `.env` at the repository's root to change them.

`backend/requirements*.txt` are generated from the `.in` files, in `backend/`, with
`uv pip compile requirements-dev.in --python-version 3.13 --universal --generate-hashes --exclude-newer "<two weeks ago>" -o requirements-dev.txt`
(and the same for `requirements.in`). `DOCS-SOURCES.md` lists every direct dependency in `frontend/package.json` and `backend/*.in` and its docs, as
`frontend/tests/unit/docs-sources.test.ts` checks.

## Licence

MIT. Made by Manuel Campos.

---

# ALB-SAM (español)

Balanceo de línea y capacidad a partir de una secuencia de operaciones. La aplicación se construye por
piezas: ya están el lector del archivo de secuencia, una copia exacta del formato del
[Sequence builder](https://github.com/ccmanuelf/sequence-builder) revisada por una prueba, y la pantalla que carga un archivo de
secuencia, lo guarda tal como llegó en una base de datos local (`backend/data/alb-sam.db`, solo en tu máquina) y muestra
sus pasos, solo lectura. Para una secuencia abierta, un escenario de turno, descansos, paro planeado, demanda y
eficiencia planeada (85% salvo que se cambie: las pérdidas de línea más allá de las tolerancias personales, por fatiga y
por demoras) da el takt (tiempo disponible ÷ demanda) y la línea del ciclo objetivo (takt × eficiencia planeada), en una
gráfica que sombrea la franja entre ambos como pérdidas planeadas, no tiempo de sobra, con el cálculo paso a paso. Un
escenario sin tiempo disponible o sin demanda se rechaza antes de cualquier división, nombrando el dato, y un campo
vacío nunca se toma como 0. Los escenarios no se guardan. Las estaciones y el balanceo llegan después. El botón Guía de la barra superior abre la guía de uso, en inglés y en español: una sección por función, con sus fórmulas y ejemplos resueltos, cada uno con su fuente. Qué hará y cómo se revisa está en [`SPEC.md`](SPEC.md) (en
inglés). Instalación, uso y pruebas: los comandos de arriba. Licencia MIT. Hecho por Manuel Campos.
