# Sample sequences

The two sequence files here are the Sequence builder's two t-shirt samples, each exported from that app at its
`main` commit `7825686` (https://github.com/ccmanuelf/sequence-builder/commit/7825686): its samples route loaded them
into a temporary database of its own, and its JSON file route (`/api/products/<key>/versions/1/file`) gave each file,
kept here byte for byte (a new export differs only in `created_at`, the time of the export). Each is version 1, released. Their steps are the studies' operations in the Sequence
builder's own words, each step's allowed minutes worked back from the study's printed SMV, marked estimates. Their
step links (predecessors) are the Sequence builder's estimate of standard build order, said in each file's note; the
studies give the operation order and SMV only:

- `sample-basic-t-shirt-v1.json`: Rahman, Baten, Hoque and Mahmud (2023), International Journal of Industrial
  Management 17(3), https://journal.ump.edu.my/ijim/article/download/8955/2955 (retrieved 2026-12-27 by the Sequence
  builder; SPEC.md gives 2026-12-26), 19 operations, 6.840 SMV per piece.
- `sample-placket-t-shirt-v1.json`: Aziz and Parvin (2019), Journal of Engineering Science 10(2), pp. 13-18,
  https://www2.kuet.ac.bd/JES/images/files/v102/02_JES_225_21-10-2019.pdf (retrieved 2026-12-27 by the Sequence
  builder), 31 operations, 16.08 SMV per piece.

`backend/tests/test_samples.py` reads each through `backend/app/sequence_file.py` and checks those totals. To take a
newer export, replace both files with the Sequence builder's own output and update the commit above.
