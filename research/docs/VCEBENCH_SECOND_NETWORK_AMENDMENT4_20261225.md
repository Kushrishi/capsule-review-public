# VCEBench second-network rerun: Amendment 4 (25 December 2026)

Exploratory study; not independent patient validation or external replication. Records one item the frozen plan
asks for before training (run order step 2): "Galar download time: measured on the first archive and added before
step 2." Written before training started; no scientific rule changes.

## Galar download time (figshare+ 25304616 v2, Vancouver desktop)

| Archive | Size | Transfer | Notes |
| --- | --- | --- | --- |
| Galar_Frames_51_to_60.7z (first) | 202.69 GB | about 3.5 h of transfer, plus a 2 h 18 min gap | connection dropped at 31% (curl exit 56); resumed from the partial file; MD5 ok |
| Galar_Frames_41_to_50.7z | 173.94 GB | about 3 h | first attempt, no drops; MD5 ok |
| 31-40, 11-20, 21-29_2, 1-10 | 172.4 GB together | downloaded one ahead while the previous archive was processed | all first attempts; MD5 ok |

All six archives (549.0 GB) were downloaded, checked and processed between 24 Dec 19:49 and 25 Dec 10:55 UTC.
All 60 exams were prepared (3,278,984 frames, equal to the split file); exam 30 was in `Galar_Frames_21_to_29_2.7z`.
The originals were deleted after their checks, as planned. The 100 GB floor was never approached (lowest free
space about 220 GB, during archive 41-50).
