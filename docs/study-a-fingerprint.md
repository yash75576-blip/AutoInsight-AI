# Study A fingerprint

Published on 2 January 2027, after the tag `study-a-methods` and before the engine was frozen.

```
5e812d5f00dab8b6bddc1f35cf20752b7ac3971d927d9d8e13f6be8d621824aa
```

This is the SHA-256 of a private list. The list holds the SHA-256 of the settings file, the code
that made the data, and every calibration and final table and label, along with the library
versions. If any of them changes, this number no longer matches.

The data follows [the test spec](study-a-test-spec.md). Person B made it once and has not run any
method on it. AI helped write the code and choose the settings.

After the final run we publish everything, so that anyone can check it. To check the list itself,
run `sha256sum private-list.json`. Then compare each file with its entry in the list.
