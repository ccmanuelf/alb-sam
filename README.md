# ALB-SAM

Line balancing and capacity from an operation sequence: takt, stations, people, machines and output.
The app is being built in pieces, in the order the build plan sets. So far: the reader for the shared sequence file,
and the screen that loads a sequence file saved by the Sequence builder, keeps it in a local database as it came and
shows its steps, read only. A file the reader refuses is turned away with one line for each problem, naming the step.
For an opened sequence, a scenario of shift, breaks, planned downtime, demand and planned efficiency (85% unless
changed, the line losses beyond the personal, fatigue and delay allowances) gives takt (available time ÷ demand) and the
target cycle line (takt × planned efficiency), on a chart that shades the band between them as planned losses, not
spare time, with the math shown step by step. A scenario with no available time or no demand is refused before any
division, naming the input, and a blank is never read as 0. Scenarios are not saved. Against that target cycle line,
stations are proposed by the ranked positional weight method, from each step's allowed minutes worked out from the
file (basic minutes plus the personal and fatigue allowance, and the machine delay allowance for a machine step), on a
stacked chart with takt and the target line and a list of stations with their steps and totals. A step can be moved by
hand to another station or a new one, on the chart itself or with a form for the keyboard: a move that would put a step
before one it must follow is refused, naming both steps, and one that takes a station past the target line is made and
flagged. A step whose time basis is per bundle joins the balance with its share per piece, (allowed minutes per
bundle) ÷ (bundle size), the bundle size set beside the scenario, 12 pieces unless changed (SPEC D4), so a smaller lot
costs more per piece: 1.20 min at 15% over 12 pieces is 1.20 × 1.15 ÷ 12 = 0.115 min per piece, the owner's example
(SPEC known answers, owner, 2026-12-25). Each station shows its waiting per piece, the slowest station's cycle less its own. Another loaded sequence can be
planned on the same scenario as another model: each model is balanced on its own, with its own stations, chart, people
and capacity, and a station past the target line is listed for its model, never averaged with another's. With a
pack-out quantity entered (no default), pitch = takt × pack-out quantity shows with the takt (Lean Enterprise
Institute, Lean Lexicon, "Pitch"). Balances are not saved. Each
station has one operator, or more working in parallel, each doing the whole station's work on different pieces; each
has a performance rate, 100% unless changed, and may have a grade on a step from an editable list that starts at A 100%,
B 60% and C 40% of the hourly target. A station's time for an operator is (allowed minutes) ÷ (grade, or else rate);
its cycle, 60 ÷ (the sum over its operators of 60 ÷ that operator's time), is what the chart and the target-line flag
use. A crew is the people who do a step together, so it does not shorten the step; a station's people are its
operators × the largest crew among its steps. For each machine type, machines needed = (machine time per piece × demand) ÷ (available
time × planned efficiency), Prasanta Sarkar's formula (Online Clothing Study), with unattended run time added toward
the machine and not the operator (SPEC S6, not Sarkar's). Whole machines are the exact machines needed rounded up, and
a figure is shown exactly, or rounded half up to 2 decimals when its division does not end; these two and the crew and
parallel-operator rules are the app's rules, decided with the owner on 2026-12-27. Under the balance, capacity is given
in pieces from the slowest station, never the average: a station makes the sum over its operators of 60 ÷ (that
operator's time) pieces an hour, and per shift over the scenario's available time; the bottleneck station is named.
Beside it are the theoretical output (60 × operators ÷ labour content per piece, the allowed minutes × crew summed over
the steps), the balance efficiency (output ÷ theoretical), the forecast (output × planned efficiency, never theoretical × efficiency), pieces per operator, and,
when the forecast falls below the demand, a flag with the gap per hour and per shift. An optional actual result
(pieces made, minutes worked by all operators together, off-standard minutes) gives earned minutes (pieces × labour
content per piece) and the on-standard, global and scenario efficiencies; minutes worked of 0 or less, or off-standard
minutes not below them, are refused by name. Percentages show at most 2 decimals, rounded half up, as planned
efficiency does.
The balance file is this balance as JSON, written by the backend: the sequence version, the scenario, operators and
grades, stations and their steps, and the figures, minutes and quantities only (an operator's performance as a
percent, no rate or cost). Its schema and an example file, made up to show the format, are in `balance-format/`,
listed in its `CHECKSUMS.sha256`. To load it back, load and open the same sequence version first; it then restores the
balance, and every figure is worked out again. A file of another format, of a newer version, with a rate or a cost, or
for another sequence version or one not loaded is refused by name. Calculator limits (SPEC S8) come in a later piece.
The Guide button in the app bar opens the User Guide, in English and Spanish: one section per feature, with its
formulas and worked examples, each with its source. What it will do, and how it is checked, is in [`SPEC.md`](SPEC.md).

## The sequence file

The [Sequence builder](https://github.com/ccmanuelf/sequence-builder) owns the sequence file format and the allowance
rule. This repository keeps an exact copy of them:

- `format/` holds the schema and the example files, the same files as the Sequence builder's.
- `backend/app/sequence_file.py` reads and checks a file, the same code as the Sequence builder's.
- `backend/app/allowances.py` works out each step's allowed minutes, exactly, the same code as the Sequence
  builder's, so a step gives the same allowed minutes in both apps.
- `format/CHECKSUMS.sha256` lists those files. A test checks the files against the list, and in CI a second
  test checks the list against the Sequence builder's list on its `main` branch.

To take a change, copy `format/` (with its `CHECKSUMS.sha256`), `backend/app/sequence_file.py` and
`backend/app/allowances.py` from the Sequence builder, and copy its `backend/tests/test_sequence_file.py` too, keeping
this repository's two assertion messages that point to the Sequence builder. The values in `format/examples/` are made up to show the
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
vacío nunca se toma como 0. Los escenarios no se guardan. Frente a esa línea del ciclo objetivo se proponen estaciones
por el método de peso posicional ordenado, con los minutos permitidos de cada paso calculados a partir del archivo
(minutos básicos más la tolerancia personal y por fatiga, y la de demoras de máquina en un paso de máquina), exactos y
con el mismo código del Sequence builder (`backend/app/allowances.py`, copia exacta revisada por la misma prueba), en una
gráfica apilada con el takt y la línea objetivo y una lista de estaciones con sus pasos y totales. Un paso puede moverse
a mano a otra estación o a una nueva, en la gráfica misma o con un formulario para el teclado: un movimiento que pondría
un paso antes de uno que debe ir primero se rechaza, nombrando ambos pasos, y uno que lleva una estación más allá de la
línea objetivo se hace y se señala. Un paso cuya base de tiempo es por bulto entra al balanceo con su parte por pieza,
(minutos permitidos por bulto) ÷ (tamaño de bulto), con el tamaño de bulto junto al escenario, 12 piezas salvo que se
cambie (SPEC D4), así que un lote más chico cuesta más por pieza: 1,20 min al 15% entre 12 piezas son 1,20 × 1,15 ÷ 12 =
0,115 min por pieza, el ejemplo del propietario (respuestas conocidas del SPEC, propietario, 2026-12-25). Cada estación muestra su espera por pieza, el ciclo de la estación más
lenta menos el suyo. Otra secuencia cargada puede planearse en el mismo escenario como otro modelo: cada modelo se
balancea por su cuenta, con sus propias estaciones, gráfica, personas y capacidad, y una estación más allá de la línea
objetivo se lista para su modelo, nunca promediada con la de otro. Con una cantidad por empaque escrita (sin valor
inicial), el pitch = takt × cantidad por empaque se muestra con el takt (Lean Enterprise Institute, Lean Lexicon,
"Pitch"). Los balanceos no se guardan. Cada estación tiene un operario, o más trabajando en paralelo, cada uno con todo el
trabajo de la estación en piezas distintas; cada uno tiene un ritmo de desempeño, 100% salvo que se cambie, y puede
tener un grado en un paso, de una lista editable que empieza en A 100%, B 60% y C 40% de la meta por hora. El tiempo de
la estación para un operario es (minutos permitidos) ÷ (grado, o si no ritmo); su ciclo, 60 ÷ (la suma sobre sus
operarios de 60 ÷ el tiempo de ese operario), es el que usan la gráfica y el señalamiento de la línea objetivo. Una
cuadrilla es la gente que hace un paso junta, así que no acorta el paso; las personas de una estación son sus operarios
× la cuadrilla más grande entre sus pasos. Para cada tipo de máquina, máquinas necesarias = (tiempo de máquina por pieza × demanda) ÷ (tiempo disponible ×
eficiencia planeada), la fórmula de Prasanta Sarkar (Online Clothing Study), con el tiempo de marcha sin atención
sumado a la máquina y no al operario (SPEC S6, no de Sarkar). Las máquinas enteras son las máquinas necesarias exactas
redondeadas hacia arriba, y una cifra se muestra exacta, o redondeada a 2 decimales, la mitad hacia arriba, cuando su
división no termina; estas dos y las reglas de cuadrillas y de operarios en paralelo son reglas de la aplicación,
decididas con el propietario el 2026-12-27. Bajo el balanceo, la capacidad se da en piezas desde la estación más lenta,
nunca desde el promedio: una estación hace la suma sobre sus operarios de 60 ÷ (el tiempo de ese operario) piezas por
hora, y por turno sobre el tiempo disponible del escenario; se nombra la estación cuello de botella. Junto a ella están
la producción teórica (60 × operarios ÷ contenido de trabajo por pieza, los minutos permitidos × cuadrilla sumados sobre
los pasos), la eficiencia de balanceo (producción ÷ teórica), el
pronóstico (producción × eficiencia planeada, nunca teórica × eficiencia), las piezas por operario y, cuando el
pronóstico queda por debajo de la demanda, un señalamiento con el faltante por hora y por turno. Un resultado real
opcional (piezas hechas, minutos trabajados por todos los operarios juntos, minutos fuera de estándar) da los minutos
ganados (piezas × contenido de trabajo por pieza) y las eficiencias en estándar, global y sobre el escenario; unos minutos
trabajados de 0 o menos, o unos minutos fuera de estándar que no son menos que ellos, se rechazan nombrándolos. Los
porcentajes se muestran con a lo más 2 decimales, la mitad hacia arriba, como la eficiencia planeada. El archivo de
balanceo es este balanceo en JSON, escrito por el backend: la versión de la secuencia, el escenario, los operarios y
grados, las estaciones y sus pasos, y las cifras, solo minutos y cantidades (el desempeño de un operario como
porcentaje, sin tarifa ni costo). Su esquema y un archivo de ejemplo, hecho para mostrar el formato, están en
`balance-format/`, listados en su `CHECKSUMS.sha256`. Para cargarlo de nuevo, cargue y abra primero la misma versión de
la secuencia; entonces restaura el balanceo, y cada cifra se calcula otra vez. Un archivo de otro formato, de una
versión más nueva, con una tarifa o un costo, o de otra versión de la secuencia o de una que no está cargada se rechaza
nombrándolo. Los límites de las calculadoras (SPEC S8) vienen en una parte posterior. El botón Guía de la barra superior abre la guía de uso, en inglés y en español: una sección por función, con sus fórmulas y ejemplos resueltos, cada uno con su fuente. Qué hará y cómo se revisa está en [`SPEC.md`](SPEC.md) (en
inglés). Instalación, uso y pruebas: los comandos de arriba. Licencia MIT. Hecho por Manuel Campos.
