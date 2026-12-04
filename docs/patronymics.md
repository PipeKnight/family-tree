# Patronymic audit

Run the public check locally from the repository root:

```sh
python3 scripts/check_patronymics.py --public data/public.ged
```

The check reports people with one named, confirmed biological father and no
recorded patronymic. It treats an existing masked patronymic as present, but a
masked given name or surname alone does not count. It ignores surnames between
GEDCOM slashes when inspecting `NAME`, also reads its structured `GIVN`, and
recognizes existing modern and historical possessive forms. It does not derive
a spelling, determine whether a patronymic is correct, or decide that someone
must have one. A source may legitimately leave it unknown. Review the record and
sources, and keep editorial variants distinct from attested forms.

Fatherhood must be confirmed by a biological family record. Hypotheses,
adoption, foster/step-parentage, and ambiguous or unnamed fathers are not
actionable gaps. Use this as a research prompt, not as permission to publish
private information; only add an approved mask to a public living person's
record. The protected full tree is not a CI input.

CI reports the check as advisory. To compare aggregates on a private copy,
run `python3 scripts/check_patronymics.py --json /local/full.ged` without
`--public`. Do not add the private copy or its data to the repository.
The optional `--strict` sets exit status 1 when any gaps exist; invalid or
unreadable inputs always return 2. `--public` adds stable public card URLs,
never GEDCOM IDs or raw names.
