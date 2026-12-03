# App Reg Def design docs

The App Reg Def capability resolves an application to its registry definition, downloads its deployment
descriptor or solution descriptor, and does CRUD on the application and registry definitions.

## Documentation map

Shared, read first:

- [model.md](model.md) - the objects and the repository layout.

Library:

- [library/interface-spec.md](library/interface-spec.md) - the python client.

Service:

- [service/architecture.md](service/architecture.md) - components, flows, topology.
- [service/consistency-and-sync.md](service/consistency-and-sync.md) - cache, resync, commit race.
- [service/api-reference.md](service/api-reference.md) - the HTTP contract.
- [service/openapi.yaml](service/openapi.yaml) - the machine-readable contract.
- [service/deployment-and-operations.md](service/deployment-and-operations.md) - profiles, scaling, metrics.
