# ALB-SAM

Line balancing and capacity from an operation sequence: takt, stations, people, machines and output.
This repository is at its first piece, the reader for the shared sequence file; the app itself comes in later
pull requests.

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

## Run the tests

```bash
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install --require-hashes -r backend/requirements-dev.txt
backend/.venv/bin/python -m pytest backend
```

Python 3.13. To run the copy check locally too, set `OWNER_CHECKSUMS_URL` as `.github/workflows/checks.yml` does.

## Licence

MIT. Made by Manuel Campos.

---

# ALB-SAM (español)

Balanceo de línea y capacidad a partir de una secuencia de operaciones. Este repositorio va en su primera pieza:
el lector del archivo de secuencia, una copia exacta del formato del
[Sequence builder](https://github.com/ccmanuelf/sequence-builder), revisada por una prueba. La aplicación llega
en pull requests posteriores. Pruebas: los tres comandos de arriba. Licencia MIT. Hecho por Manuel Campos.
