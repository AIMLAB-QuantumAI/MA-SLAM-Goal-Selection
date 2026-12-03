# TASK-016 Training/Validation Spawn Split Validation

Status: **PARTIAL**

## Static geometry validity

- Protected TASK-014 geometry validation: `True`
- Training/model-selection counts: `240` / `60`
- Minimum held-out distance: `1.500000000000 m` (required `1.50 m`)
- Minimum registry distance: `2.061552812809 m` (required `1.00 m`)

## Held-out leakage and split separation

- Held-out hash/fingerprint exclusion: `True`
- Training/validation hash and fingerprint separation: `True`

## Real reset-only validity

- Primary captures: `293`; all capture files: `295`
- Unique primary fingerprints: `293`
- Real reset contract: `False`
- TR000/VA000 repeat reproducibility: `True`
- Candidate-slot distribution: `{"count": 293, "histogram": {"13": 1, "23": 1, "32": 291}, "maximum": 32, "mean": 31.90443686006826, "minimum": 13}`
- Candidate-valid-edge distribution: `{"count": 293, "histogram": {"100": 5, "101": 1, "102": 2, "103": 1, "104": 2, "105": 2, "106": 2, "107": 5, "108": 5, "109": 2, "110": 1, "111": 2, "115": 2, "116": 1, "117": 1, "118": 3, "119": 2, "122": 1, "123": 1, "126": 1, "127": 1, "128": 1, "42": 2, "46": 1, "47": 2, "48": 2, "49": 2, "50": 1, "51": 1, "52": 1, "53": 3, "54": 1, "55": 2, "56": 1, "57": 1, "58": 6, "59": 2, "60": 7, "61": 2, "62": 4, "63": 7, "64": 13, "65": 9, "66": 9, "67": 5, "68": 3, "69": 5, "70": 6, "71": 6, "72": 8, "73": 10, "74": 7, "75": 1, "76": 4, "77": 3, "78": 11, "79": 8, "80": 8, "81": 7, "82": 8, "83": 7, "84": 7, "85": 3, "86": 4, "87": 10, "88": 2, "89": 3, "90": 2, "91": 6, "92": 5, "93": 3, "94": 3, "95": 6, "96": 2, "97": 4, "98": 1, "99": 2}, "maximum": 128, "mean": 79.69283276450511, "minimum": 42}`

## Limitations

- This validates fixed-map spawn geometry and reset-only observations, not learned-policy behavior.
- Candidate availability is descriptive runtime evidence, not a performance metric.
- The final POHANG-SPAWN-EVAL-V1 suite remains held out.

## Failures

- capture collection must contain exactly 302 unique capture IDs
- missing primary capture TR102
- missing primary capture TR108
- missing primary capture TR150
- missing primary capture TR196
- missing primary capture TR224
- missing primary capture VA048
- missing primary capture VA056
- primary complete fingerprints are not unique

