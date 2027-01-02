# ALB-SAM

Line balancing and capacity from an operation sequence: takt, stations, people, machines and output.
The app is being built in pieces, in the order the build plan sets. Its first screen, the front door, asks "Can my line
make N pieces today with these people?": pick a released sequence, type the demand and the people present, and the
shift starts at 480 min with no breaks or planned downtime at 85% planned efficiency (the SPEC's known answer for the
basic t-shirt sample, and its default efficiency), one tap away to change. The answer comes from the same functions as
the screens below, with no arithmetic of its own: the stations proposed for that demand, one operator at 100% at each,
and at each station past the exact target line ceil(cycle ÷ target cycle) parallel operators (the rule is one function,
`parallel_operators` in `backend/app/front_door.py`); their people are the people needed; the answer is yes when the
people present reach them and that balance's forecast,
from its slowest station, covers the demand, otherwise no, with the people short and the pieces short for the people
the line has: with fewer present than needed, demand less the line target of those present; with enough, demand less
the forecast (the page and the exports say which). Beside it stands the line target of the people present, Islam et al.'s target, (60 × people ÷ labour content
per piece) × available hours × planned efficiency, which counts every person busy all the time, so it is a target and
not the output: 12 people on the basic t-shirt sample over 480 min at 85% give 715.79 pieces, 842.10 at 100% (SPEC,
known answers, 715.8 and 842.1 ± 0.1). The proposed balance's stacked chart is shown under it. With no released
sequence it says so and loads the two sample t-shirts in one tap: the Sequence builder's two samples, exported from that
app and kept byte for byte in `backend/app/sample-files/`, whose `SOURCES.md` names the commit and the two studies
(6.840 and 16.08 SMV per piece). The answer exports as CSV, XLSX and PDF, in English or Spanish, every figure the
route's own text, and as the balance file (JSON) of its proposed balance; text a spreadsheet would read as a formula
stays text, and a character the PDF's fonts (Source Sans 3, SIL Open Font License 1.1, `backend/app/fonts/`) lack is
drawn as "?" with a line saying so. The engineer screens, below, are one tap away (the address `#sequences`). Behind
them: the reader for the shared sequence file,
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
for another sequence version or one not loaded is refused by name. Under capacity, the quote cost view (SPEC S7)
gives the cost per piece and for the volume, the scenario's demand, from post-balance minutes and the rate card, a cost
per hour for each skill level: each grade by name, and "no grade" for steps worked at the operator's own rate. Each
person on the line is paid the whole hour and the line makes its slowest station's output, so post-balance minutes per
piece are (people on the line) × (60 ÷ line output per hour), waiting included; each operator's share goes to its
steps' levels by their share of its time, and cost per piece = Σ (minutes at a level × its rate ÷ 60), with no planned
efficiency applied. The page has one rate card editor, below the balances, for every model on it; saving it prices
each model's cost view again. The card names its currency as text you type, none assumed; saving a change keeps the
next version in the local database, whose triggers refuse to edit, remove or replace a saved one, and a save made from
a version that is no longer the newest (another tab saved since) is refused, naming the newest, so it never undoes
that save. Costs are worked exactly and shown rounded half up to 2 decimals, with the math one tap away. Only a PowerUser or an Admin sees rates and costs (the permission table's entry
for the rate card, `may_see_rates` in `backend/app/access.py`, and on the page `maySeeRates`). The front door's exports carry the cost lines only for a
user who may see rates; they price the proposed balance, the people it needs, and their cost lines say so. Set `ALB_SAM_DEMO=1` for the public demo: the cost view then shows placeholder rates, made up
and labelled as placeholders on the page and in the exports, and keeps no card; a real install starts with no rates
and the view asks for them.
Calculator capacity (SPEC S8), in `backend/app/handoff.py`: the calculators are optional add-ons, and ALB-SAM runs
every calculation on its own without them. Under capacity, and under the front door's answer, a hand-off file from the
cutting-room or panel harness calculator can be loaded beside the balance shown. Its own capacity answer (format
version 2's `capacity` block) is shown as the calculator wrote it, in its own unit, a week, rounded half up to 2 places
for display: the cutting room's example file reads "Cutting room: 48846.26 pieces a week, limited by crew", the panel
harness's "Panel harness: 29.81 panels a week, limited by Formboard area". Beside it stands ALB-SAM's plan, the
balance's own forecast (slowest station × planned efficiency, the capacity panel's figure) × the hours a week the
calculator's answer used (the cutting room's `hours_per_week`; for the panel harness, whose block has no hours of its
own, the limiting area's `hours_per_person_week`, and the screen names it so), one piece counted as one of the calculator's units, with a plain flag when the plan is above
the calculator's figure. ALB-SAM does no arithmetic on the calculator's capacity figure, only compares with it. Once a calculator's figures are
loaded, ALB-SAM's own math governs every new calculation; it may differ from the calculator, because ALB-SAM has
variables or cases the calculator does not, and that does not mean the calculator is wrong (the owner, 2026-12-31). A
file with no block (format 1, as the thread and embroidery calculators write) is shown and the comparison skipped. The
reader is ALB-SAM's own, small, and checks the envelope the calculators' conventions note sets (section 6, version
1.4); a newer format, a key that names a rate or a cost, or a field written another way is refused by name. Nothing is
kept, and the exports are unchanged. The calculators' example files are in `backend/tests/fixtures/handoff/`.
Team mode and roles (SPEC S7, D5, AC7), in `backend/app/access.py` and `backend/app/accounts.py`, the same rules as
the Sequence builder's. In solo mode, the default, the app runs on its user's own machine with no sign-in, and that one
user is Admin. One permission table maps every route to the least of four roles that may call it, checked before the
route runs: a Reader opens the loaded sequences and reviews the front door's answer (its balance, people, capacity
and chart) and its exports, which carry no rate for a Reader; a Creator also loads sequences (a file or the two
samples), sets scenarios, has stations proposed, moves steps by hand and loads a balance file back; a PowerUser also
sees and edits the rate card and the cost view; an Admin also manages accounts and turns team mode on or off. The app
does not start while a route has no entry in the table, or while a route is one its guard can't check. On the
engineer screens an Admin presses "Set up team mode", names their own account and password so they are not locked
out, then creates accounts with a role, changes roles, resets passwords and disables accounts, which are never
deleted; the last enabled Admin keeps the role. A password is the only factor, so it has at least 15 characters (NIST
SP 800-63B-4, §3.1.1.2, https://pages.nist.gov/800-63-4/sp800-63b.html, retrieved 2026-12-27) and is kept only as a
salted scrypt hash from Python's standard library, at N = 2^14, r = 8, p = 1 (the interactive-login parameters of
Percival's scrypt paper, https://www.tarsnap.com/scrypt/scrypt.pdf, retrieved 2026-12-28), compared in constant time.
A sign-in starts a server-side session, kept only as its SHA-256, in an HttpOnly, SameSite=Strict cookie, Secure when
the app is served over https; it lasts 12 hours or until sign-out. Wrong passwords are counted per name and client
address: after 3 for one name from one address, or 10 from one address across names, each further try from that
address waits 2 seconds, doubling, at most 5 minutes, and a count is forgotten an hour after its last wrong try (the
Sequence builder's engineering choices, reversible in `accounts.py`). A right password from another address is not
held, and a disabled account's right password gets the same answer as a wrong one. In solo mode the app answers only
its own machine: a request from another address, or one that names the app by anything but localhost, 127.0.0.1 or
[::1] on its own port, is refused; in both modes a change (POST, PUT, PATCH, DELETE) sent from another site or origin
is refused (`backend/app/gate.py`). The page hides what a role may not use, and the backend refuses it anyway. The
public demo stays in solo mode, and refuses sign-in, team mode and the account routes. Accounts and sessions stay in
the local database: nothing about them leaves the machine.
The public demo (SPEC D1), in `backend/app/demo.py`, keeps nothing: each visitor gets a private copy, a temporary
SQLite file named by a random token in an HttpOnly, SameSite=Strict cookie (Secure over https), made on the visitor's
first API call with the two sample sequences loaded and released, so the front door answers at once. Other visitors
never see it. A copy with a sequence loaded on it is discarded after 30 minutes unused; a copy only read, after 2
minutes, and it alone makes room when 200 copies are live; when all 200 hold changes, the demo answers that it is full
(503) rather than discard one. A copy holds at most 50 MB, and a write past it is refused (507). These are engineering
choices, reversible in `demo.py`; the copies go when the app stops. A visitor whose copy with changes was discarded
gets a fresh one, and the page says so. Every screen says "Public demo: nothing is kept. Run and
export as many times as you like." and that what a visitor loads or types goes to the demo's server.
The Guide button in the app bar opens the User Guide, in English and Spanish: one section per feature, with its
formulas and worked examples, each with its source. What it will do, and how it is checked, is in [`SPEC.md`](SPEC.md).

## Works with the other apps

ALB-SAM works on its own, with its two sample t-shirts, and is one of a family of core apps. On screen, "Works with the
other apps" (at the front door's foot, beside loading a sequence, the balance file and calculator capacity) names each
one, what it adds and the file to bring or take. ALB-SAM reads the Sequence builder's sequence; the VSM builder reads the
balance (or a sequence when there is no balance); the Layout builder and the Line simulator take a sequence, a balance
or a VSM map:

- Before ALB-SAM: the [Sequence builder](https://github.com/ccmanuelf/sequence-builder) writes a product's steps and
  minutes and saves the released sequence file ALB-SAM loads.
- ALB-SAM balances it and saves the balance file.
- After ALB-SAM, planned and not released yet: the VSM builder reads the balance file, or the sequence file when there
  is no balance; the Layout builder and the Line simulator each read a sequence file, a balance file or a VSM map.
- Optional add-ons: the [cutting-room calculator](https://github.com/ccmanuelf/cutting-room-calculator) and the
  [panel harness calculator](https://github.com/ccmanuelf/panel-harness-calculator) give a hand-off file to compare
  capacity with (calculator capacity, above). The embroidery and thread consumption calculators feed the Sequence
  builder, not ALB-SAM.

The app that reads a file works it out with its own math: ALB-SAM never edits a sequence, and once a file is loaded
here, ALB-SAM's math governs; that does not make the other app wrong.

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

You need Node.js at a version `frontend/package.json` allows, Python 3.13 and uv. On macOS or Linux:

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

On Windows, in PowerShell, only the backend's lines differ, since a virtual environment keeps its Python in
`.venv\Scripts` there; each command calls that Python by its path, so the environment need not be activated:

```powershell
cd backend
uv venv .venv
uv pip install --python .venv\Scripts\python.exe --require-hashes -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest

cd ..\frontend
npm ci
npm run test:browser-install
npm run typecheck
npm test
npm run test:e2e
```

`npm run backend` finds the backend's Python in either place by itself. On Windows, the two browser tests that send a
signal to `npm run backend` alone are skipped: Windows has no such signals (`frontend/tests/e2e/backend-script.spec.ts`).

To run the copy check too, set `OWNER_CHECKSUMS_URL` before `pytest`, as `.github/workflows/checks.yml` does (in
PowerShell, `$env:OWNER_CHECKSUMS_URL = "<url>"`).

To run the app, build the page and start the backend, then open http://127.0.0.1:8721 (the same commands on macOS,
Linux and Windows); Ctrl-C stops it:

```bash
cd frontend
npm run build
npm run backend
```

To share a team install over the network, set `ALB_SAM_HOST` to the address to listen on (`0.0.0.0` for every address
of the machine) when starting the backend, open the app at http://localhost:8721 on that machine and turn team mode on
there; until then it answers other machines nothing, and it answers them nothing again once team mode is off. Put
https in front of it, with a reverse proxy of your choice on the same machine, before anyone signs in from another
machine: without it, passwords and session cookies cross the network in the clear. The proxy keeps the Host header the
browser sent and sends `X-Forwarded-Proto` and `X-Forwarded-For`, which the backend trusts from 127.0.0.1 only: the
cookie is then marked Secure, and wrong passwords are counted per real client address. The app ships no proxy.

To host the public demo, build the page and install the backend's runtime dependencies on the host (a Linux host,
as these commands are written), then start the backend with `ALB_SAM_DEMO=1`, bound to the address and port the host gives (here, a `PORT` variable and every
address, `0.0.0.0`; use whatever your host names):

```bash
cd frontend
npm ci
npm run build
cd ../backend
uv venv .venv
uv pip install --python .venv/bin/python --require-hashes -r requirements.txt
ALB_SAM_DEMO=1 .venv/bin/python -m uvicorn --factory app.main:create_app --host 0.0.0.0 --port "$PORT" --workers 1
```

Keep `--workers 1`: the visitors' copies live in the server process, so a host that sets `WEB_CONCURRENCY` (which
uvicorn reads as its number of workers) would split them between workers, and a visitor's next call could reach one
that does not hold their copy.

`ALB_SAM_DEMO=1` is the only setting the demo needs; it does not read `ALB_SAM_DB`. It answers any client by any host
name, and still refuses a change sent from another site or origin. Behind the host's https proxy, it reads
`X-Forwarded-Proto` only to mark the visitor cookie Secure. The copies live in a new folder under the system's
temporary folder, outside the served page.

Outside the public demo, the loaded sequences, the rate card and the accounts live in `backend/data/alb-sam.db`, on your machine only; set `ALB_SAM_DB` to keep the file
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
piezas. Su primera pantalla, la de inicio, pregunta "¿Mi línea puede hacer N piezas hoy con estas personas?": elija una
secuencia liberada, escriba la demanda y las personas presentes, y el turno empieza en 480 min sin descansos ni paro
planeado, al 85% de eficiencia planeada (la respuesta conocida del SPEC para la camiseta básica de muestra, y su
eficiencia inicial), a un toque de cambiarse. La respuesta sale de las mismas funciones que las pantallas de abajo, sin
cálculo propio: las estaciones propuestas para esa demanda, un operario al 100% en cada una, y en cada estación más
allá de la línea objetivo exacta, techo(ciclo ÷ ciclo objetivo) operarios en paralelo (la regla es una función,
`parallel_operators` en `backend/app/front_door.py`); sus personas son las necesarias; la respuesta es sí cuando las
personas presentes las alcanzan y el pronóstico de ese balanceo, desde su
estación más lenta, cubre la demanda, y si no es no, con las personas que faltan y las piezas que faltan para las
personas que tiene la línea: con menos presentes que las necesarias, demanda menos la meta de línea de los presentes;
con suficientes, demanda menos el pronóstico (la página y las exportaciones dicen cuál). Junto a ella está la meta de línea de las personas presentes, la meta de Islam et al., (60 × personas ÷
contenido de trabajo por pieza) × horas disponibles × eficiencia planeada, que cuenta a cada persona ocupada todo el
tiempo, así que es una meta y no la producción: 12 personas con la camiseta básica de muestra en 480 min al 85% dan
715,79 piezas, 842,10 al 100% (SPEC, respuestas conocidas, 715,8 y 842,1 ± 0,1). Debajo se muestra la gráfica apilada
del balanceo propuesto. Sin una secuencia liberada lo dice y carga las dos camisetas de muestra con un toque: las dos
muestras del Sequence builder, exportadas desde esa aplicación y guardadas byte por byte en `backend/app/sample-files/`,
cuyo `SOURCES.md` nombra el commit y los dos estudios (6,840 y 16,08 SMV por pieza). La respuesta se exporta en CSV,
XLSX y PDF, en inglés o español, cada cifra con el texto de la ruta, y como el archivo de balanceo (JSON) de su
balanceo propuesto; un texto que una hoja de cálculo leería como fórmula queda como texto, y un carácter que las
fuentes del PDF (Source Sans 3, SIL Open Font License 1.1, `backend/app/fonts/`) no tienen se dibuja como "?" con una
línea que lo dice. Las pantallas de ingeniería están a un toque (la dirección `#sequences`). Detrás de ellas ya están el lector del archivo de secuencia, una copia exacta del formato del
[Sequence builder](https://github.com/ccmanuelf/sequence-builder) revisada por una prueba, y la pantalla que carga un archivo de
secuencia, lo guarda tal como llegó en una base de datos local (`backend/data/alb-sam.db`, solo en tu máquina; en la demostración pública, una copia temporal en su servidor) y muestra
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
nombrándolo. Bajo la capacidad, la vista de costo de cotización (SPEC S7) da el costo por pieza y del volumen, la
demanda del escenario, a partir de los minutos después del balanceo y la tarjeta de tarifas, un costo por hora para cada
nivel de habilidad: cada grado por su nombre, y "sin grado" para los pasos hechos al ritmo propio del operario. Cada
persona de la línea cobra la hora completa y la línea hace la producción de su estación más lenta, así que los minutos
después del balanceo por pieza son (personas en la línea) × (60 ÷ producción de la línea por hora), espera incluida; la
parte de cada operario va a los niveles de sus pasos según su parte de su tiempo, y costo por pieza = Σ (minutos en un
nivel × su tarifa ÷ 60), sin aplicar la eficiencia planeada. La tarjeta nombra su moneda como texto que usted escribe,
sin suponer ninguna; guardar un cambio conserva la versión siguiente en la base de datos local, cuyos disparadores se
niegan a editar o quitar una guardada. Los costos se calculan exactos y se muestran redondeados a 2 decimales, la mitad hacia arriba, con el
cálculo a un toque. Solo un PowerUser o un Admin ve tarifas y costos (la entrada de la tabla de permisos para la tarjeta de
tarifas, `may_see_rates` en `backend/app/access.py`, y en la página `maySeeRates`). Las exportaciones de la pantalla de inicio llevan
las líneas de costo solo para un usuario que puede ver tarifas. Con `ALB_SAM_DEMO=1`, para la demostración pública, la
vista de costo muestra tarifas de ejemplo, inventadas y señaladas como tales en la página y en las exportaciones, y no
guarda ninguna tarjeta; una instalación real empieza sin tarifas y la vista las pide.
La capacidad de las calculadoras (SPEC S8), en `backend/app/handoff.py`: las calculadoras son complementos opcionales,
y ALB-SAM hace cada cálculo por sí sola sin ellas. Bajo la capacidad, y bajo la respuesta de la pantalla de inicio, se
puede cargar un archivo de traspaso de la calculadora de sala de corte o de arnés de tablero junto al balanceo
mostrado. Su propia respuesta de capacidad (el bloque `capacity` de la versión de formato 2) se muestra como la
calculadora la escribió, en su propia unidad, por semana, redondeada a 2 decimales, la mitad hacia arriba, solo para
mostrarla: el archivo de ejemplo de la sala de corte da "Sala de corte: 48846,26 piezas por semana, limitada por crew",
el del arnés de tablero "Arnés de tablero: 29,81 panels por semana, limitada por Formboard area". Junto a ella está el
plan de ALB-SAM, el pronóstico propio del balanceo (estación más lenta × eficiencia planeada, la cifra del panel de
capacidad) × las horas por semana que usó la respuesta de la calculadora (las `hours_per_week` de la sala de corte; para
el arnés de tablero, cuyo bloque no tiene horas propias, las `hours_per_person_week` de su área limitante, y la pantalla
lo dice así), contando una pieza como una unidad de la
calculadora, con una marca clara cuando el plan está por encima de la cifra de la calculadora. ALB-SAM no hace ninguna cuenta
con la cifra de capacidad de la calculadora, solo compara con ella. Una vez cargadas las cifras de una calculadora, las cuentas propias de ALB-SAM rigen
cada cálculo nuevo; pueden diferir de la calculadora, porque ALB-SAM tiene variables o casos que la calculadora no
tiene, y eso no quiere decir que la calculadora esté mal (el dueño, 2026-12-31). Un archivo sin el bloque (formato 1,
como lo escriben las calculadoras de hilo y de bordado) se muestra y la comparación se omite. El lector es propio de
ALB-SAM, pequeño, y revisa el sobre que fija la nota de convenciones de las calculadoras (sección 6, versión 1.4); un
formato más nuevo, una clave que nombra una tarifa o un costo, o un campo escrito de otra forma se rechaza, nombrándolo.
No se guarda nada, y las exportaciones no cambian. Los archivos de ejemplo de las calculadoras están en
`backend/tests/fixtures/handoff/`.

El modo de equipo y los roles (SPEC S7, D5, AC7) están en `backend/app/access.py` y `backend/app/accounts.py`, con las
mismas reglas que el Sequence builder. En modo individual, el predeterminado, la aplicación corre en la máquina de su
usuario sin inicio de sesión, y ese único usuario es Admin. Una sola tabla de permisos asigna a cada ruta el menor de
cuatro roles que puede llamarla, y se revisa antes de que la ruta corra: un Lector abre las secuencias cargadas y revisa
la respuesta de la puerta de entrada (su balanceo, las personas, la capacidad y la gráfica) y sus exportaciones, que no
llevan tarifas para un Lector; un Creador además carga secuencias (un archivo o las dos muestras), fija escenarios,
pide la propuesta de estaciones, mueve pasos a mano y carga de nuevo un archivo de balanceo; un PowerUser además ve y
edita la tarjeta de tarifas y la vista de costo; un Admin además administra las cuentas y activa o desactiva el modo de
equipo. La aplicación no arranca mientras una ruta no tenga entrada en la tabla, o sea una que su revisión no puede
cubrir. En las pantallas de ingeniería un Admin pulsa "Configurar el modo de equipo", nombra su propia cuenta y
contraseña para no quedarse fuera, y luego crea cuentas con un rol, cambia roles, restablece contraseñas y desactiva
cuentas, que nunca se borran; el último Admin activo conserva el rol. La contraseña es el único factor, así que tiene
al menos 15 caracteres (NIST SP 800-63B-4, §3.1.1.2, https://pages.nist.gov/800-63-4/sp800-63b.html, consultado el
2026-12-27) y se guarda solo como hash scrypt con sal, de la biblioteca estándar de Python, con N = 2^14, r = 8, p = 1
(los parámetros para inicio de sesión interactivo del artículo de Percival sobre scrypt,
https://www.tarsnap.com/scrypt/scrypt.pdf, consultado el 2026-12-28), comparado en tiempo constante. Iniciar sesión abre
una sesión del lado del servidor, guardada solo como su SHA-256, en una cookie HttpOnly y SameSite=Strict, Secure
cuando la aplicación se sirve por https; dura 12 horas o hasta cerrar sesión. Las contraseñas equivocadas se cuentan
por nombre y dirección del cliente: tras 3 para un nombre desde una dirección, o 10 desde una dirección entre todos los
nombres, cada intento siguiente desde esa dirección espera 2 segundos, el doble cada vez, hasta 5 minutos, y una cuenta
se olvida una hora después de su último intento equivocado (decisiones de ingeniería del Sequence builder, reversibles
en `accounts.py`). Una contraseña correcta desde otra dirección no espera, y la contraseña correcta de una cuenta
desactivada recibe la misma respuesta que una equivocada. En modo individual la aplicación solo responde a su propia
máquina: se rechaza una solicitud desde otra dirección, o que nombre la aplicación con algo distinto de localhost,
127.0.0.1 o [::1] en su propio puerto; en ambos modos se rechaza un cambio (POST, PUT, PATCH, DELETE) enviado desde
otro sitio u otro origen (`backend/app/gate.py`). La página oculta lo que un rol no puede usar, y el backend lo rechaza
de todos modos. La demostración pública se queda en modo individual, y rechaza el inicio de sesión, el modo de equipo y
las rutas de cuentas. Las cuentas y las sesiones se quedan en la base de datos local: nada de ellas sale de la máquina.

La demostración pública (SPEC D1), en `backend/app/demo.py`, no guarda nada: cada visitante recibe una copia privada,
un archivo SQLite temporal nombrado por un token al azar en una cookie HttpOnly y SameSite=Strict (Secure por https),
creada en la primera llamada del visitante a la API con las dos secuencias de muestra cargadas y liberadas, así que la
puerta de entrada responde de inmediato. Otros visitantes nunca la ven.
Una copia con una secuencia cargada se descarta tras 30 minutos sin uso; una copia solo leída, tras 2 minutos, y solo
ella deja lugar cuando hay 200 copias vivas; cuando las 200 tienen cambios, la demostración responde que está llena
(503) en vez de descartar una. Una copia guarda como máximo 50 MB, y una escritura más allá se rechaza (507). Son
decisiones de ingeniería, reversibles en `demo.py`; las copias se van cuando la aplicación se detiene. Un visitante
cuya copia con cambios se descartó recibe una nueva, y la página lo dice. Cada pantalla dice "Demostración pública: no se guarda nada. Calcule y exporte cuantas veces
quiera." y que lo que un visitante cargue o escriba se envía al servidor de la demostración.

Para compartir una instalación de equipo por la red, ponga en `ALB_SAM_HOST` la dirección donde escuchar (`0.0.0.0`
para todas las de la máquina) al iniciar el backend, abra la aplicación en http://localhost:8721 en esa máquina y active
ahí el modo de equipo; hasta entonces no responde nada a otras máquinas, y tampoco una vez desactivado. Ponga https
delante, con un proxy inverso de su elección en la misma máquina, antes de que alguien inicie sesión desde otra
máquina: sin él, las contraseñas y las cookies de sesión cruzan la red en claro. El proxy conserva el encabezado Host
que envió el navegador y envía `X-Forwarded-Proto` y `X-Forwarded-For`, que el backend acepta solo desde 127.0.0.1: así
la cookie se marca Secure y las contraseñas equivocadas se cuentan por la dirección real del cliente. La aplicación no
incluye un proxy.

Para alojar la demostración pública, construya la página e instale las dependencias de ejecución del backend en el
servidor (un servidor Linux, como están escritos estos comandos), y luego inicie el backend con `ALB_SAM_DEMO=1`, ligado a la dirección y el puerto que da el servidor (aquí,
una variable `PORT` y todas las direcciones, `0.0.0.0`; use lo que su servidor indique):

```bash
cd frontend
npm ci
npm run build
cd ../backend
uv venv .venv
uv pip install --python .venv/bin/python --require-hashes -r requirements.txt
ALB_SAM_DEMO=1 .venv/bin/python -m uvicorn --factory app.main:create_app --host 0.0.0.0 --port "$PORT" --workers 1
```

Deje `--workers 1`: las copias de los visitantes viven en el proceso del servidor, así que un servidor que fije
`WEB_CONCURRENCY` (que uvicorn lee como su número de procesos) las repartiría entre procesos, y la siguiente llamada de
un visitante podría llegar a uno que no tiene su copia.

`ALB_SAM_DEMO=1` es el único ajuste que necesita la demostración; no lee `ALB_SAM_DB`. Responde a cualquier cliente con
cualquier nombre de servidor, y aun así rechaza un cambio enviado desde otro sitio u otro origen. Detrás del proxy https
del servidor, lee `X-Forwarded-Proto` solo para marcar Secure la cookie del visitante. Las copias viven en una carpeta
nueva dentro de la carpeta temporal del sistema, fuera de la página servida.

**Funciona con las otras aplicaciones.** ALB-SAM funciona sola, con sus dos camisetas de muestra, y es una de una
familia de aplicaciones base. En pantalla, "Funciona con las otras aplicaciones" (al pie de la pantalla de inicio, junto
a la carga de una secuencia, al archivo de balanceo y a la capacidad de las calculadoras) nombra cada una, lo que aporta
y el archivo que se trae o se lleva. ALB-SAM lee la secuencia del Sequence builder; el VSM builder lee el balanceo (o una
secuencia si no hay balanceo); el Layout builder y el Line simulator toman una secuencia, un balanceo o un mapa VSM:

- Antes de ALB-SAM: el [Sequence builder](https://github.com/ccmanuelf/sequence-builder) escribe los pasos y minutos de
  un producto y guarda el archivo de secuencia liberado que ALB-SAM carga.
- ALB-SAM lo balancea y guarda el archivo de balanceo.
- Después de ALB-SAM, planeadas y aún sin publicar: el VSM builder lee el archivo de balanceo, o el archivo de secuencia
  si no hay balanceo; el Layout builder y el Line simulator leen cada uno un archivo de secuencia, un archivo de
  balanceo o un mapa VSM.
- Complementos opcionales: la [calculadora de sala de corte](https://github.com/ccmanuelf/cutting-room-calculator) y la
  [calculadora de arnés de tablero](https://github.com/ccmanuelf/panel-harness-calculator) dan un archivo de traspaso
  para comparar la capacidad (la capacidad de las calculadoras, arriba). Las calculadoras de bordado y de consumo de
  hilo alimentan al Sequence builder, no a ALB-SAM.

La aplicación que lee un archivo lo calcula con sus propias cuentas: ALB-SAM nunca edita una secuencia, y una vez
cargado aquí un archivo, rigen las cuentas de ALB-SAM; eso no quiere decir que la otra aplicación esté mal.

El botón Guía de la barra superior abre la guía de uso, en inglés y en español: una sección por función, con sus fórmulas y ejemplos resueltos, cada uno con su fuente. Qué hará y cómo se revisa está en [`SPEC.md`](SPEC.md) (en
inglés). Instalación, uso y pruebas: los comandos de arriba, en macOS o Linux y en Windows con PowerShell, donde solo
cambian las líneas del backend, porque el entorno virtual guarda su Python en `.venv\Scripts`
(`.venv\Scripts\python.exe`, llamado por su ruta, sin activar el entorno); en Windows se omiten las dos pruebas de
navegador que envían una señal solo a `npm run backend`, porque Windows no tiene esas señales. Licencia MIT. Hecho por Manuel Campos.
