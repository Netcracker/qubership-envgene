# Glossary

How to maintain [`docs/glossary.md`](/docs/glossary.md). The glossary is a link index in the Diataxis Reference
quadrant: it lists the terms that recur across the docs and links each one to the document that defines it. It
holds no definitions.

- [Glossary](#glossary)
  - [Add a term](#add-a-term)
  - [A term with several meanings](#a-term-with-several-meanings)
  - [Distinct from the document that owns the term](#distinct-from-the-document-that-owns-the-term)

## Add a term

A term gets an entry when more than one document uses it. A term local to one document is defined there and stays
out of the glossary.

1. Define the term in the document that owns it, under a heading the entry can link to.
2. Add one line under `## Terms with one meaning`, in alphabetical order:

```markdown
- **Effective Set** - see [Effective Set
  Structure](/docs/features/calculator-cli.md#version-20-effective-set-structure).
```

An abbreviation gets its own line that links to the same place as the full term.

## A term with several meanings

A term whose meaning depends on where it appears moves to `## Terms with several meanings`, under a `###` heading
that is also added to the table of contents. Each sense is a numbered item: a short bold label, the field or ADR
where the sense appears, and a link to the document that defines it.

```markdown
### Definition

1. **Application and Registry Definition** - AppDef and RegDef, rendered, overridden, then effective. See [Application
   and Registry Definition](/docs/features/app-reg-defs.md).
2. **Artifact Definition** - locates the Environment Template Artifact only. See [Artifact
   Definition](/docs/envgene-objects.md#artifact-definition).
```

The label tells the senses apart. It does not replace the definition.

## Distinct from the document that owns the term

What the term means, its fields, and why it exists belong in the linked document: an
[object-model reference](/.apm/skills/writing-docs/references/object-model-reference.md) for an object, a
[feature doc](/.apm/skills/writing-docs/references/feature.md) for a capability. An entry that starts to explain the
term is a second definition that drifts from the first.
