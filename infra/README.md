# Cloud setup as code

Optional Terraform modules for the Google and Microsoft side of Janus, and one example each for Terraform and Pulumi that uses both. How to use them: [`docs/docs/cloud-setup.md`](../docs/docs/cloud-setup.md).

| Path | Contents |
| --- | --- |
| `modules/google/` | Enables the Google APIs; outputs what to enter for the OAuth client |
| `modules/microsoft/` | The Entra ID app registration, its permissions and, if wanted, admin consent |
| `examples/terraform/`, `examples/pulumi/` | A main setup with both modules |

`task infra:check` checks the format, validates everything and runs the module tests with stand-in providers, so it needs no cloud account.
