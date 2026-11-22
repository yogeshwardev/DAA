# Benchmark results

Vocabulary: **82,834 words** (frequency list), seed 2026.

## Module 1 - Trie construction

| Metric | Value |
|---|---|
| Words inserted | 82,834 |
| Trie nodes | 204,931 |
| Build time | 0.465 s |
| Memory used | 42.4 MB (512 B/word) |
| Search, average | 1.783 us |
| Search, length 3 | 0.627 us |
| Search, length 6 | 1.029 us |
| Search, length 9 | 1.319 us |
| Search, length 12 | 1.885 us |

## Module 2 - Top-k autocomplete

| Method | Avg latency | p95 | Max | Avg nodes visited |
|---|---|---|---|---|
| plain | 5.513 ms | 22.437 ms | 65.734 ms | 4238.2 |
| pruned | 0.068 ms | 0.167 ms | 0.438 ms | 109.3 |

Target < 50 ms. Top-k hit rate (intended word appears in the top k):

| Prefix length | k = 5 | k = 10 |
|---|---|---|
| 1 | 35.4% | 45.1% |
| 2 | 52.8% | 63.4% |
| 3 | 75.5% | 86.3% |
| 4 | 90.2% | 96.2% |

## Module 3 - Spell suggestion

| Test set | Cases | Top-1 correct | Top-3 correct | Avg time |
|---|---|---|---|---|
| real | 165 | 156 (94.5%) | 163 (98.8%) | 29.48 ms |
| synthetic | 500 | 456 (91.2%) | 496 (99.2%) | 13.27 ms |

Synthetic top-3 accuracy by error type: insertion 100.0%, deletion 97.5%, substitution 99.2%, transposition 100.0%

### BK-tree vs brute force (same queries, same Levenshtein DP)

| Vocabulary | Brute force | BK d=1 | Speed-up d=1 | BK d=2 | Speed-up d=2 | Compared (d=2) |
|---|---|---|---|---|---|---|
| 10,000 | 317.9 ms | 9.57 ms | 33.2x | 49.54 ms | 6.4x | 28.62% |
| 20,000 | 494.3 ms | 22.5 ms | 22.0x | 112.26 ms | 4.4x | 26.35% |
| 40,000 | 899.1 ms | 31.24 ms | 28.8x | 189.29 ms | 4.7x | 24.36% |
| 82,834 | 2713.8 ms | 82.78 ms | 32.8x | 606.24 ms | 4.5x | 22.15% |

BK-tree results identical to brute force: **True**.
