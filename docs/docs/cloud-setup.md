# Cloud setup as code

Janus needs an OAuth client at Google and an app registration at Microsoft before anyone can connect an account. [Integrations](integrations.md#google) describes both by hand. This page is the shortcut for operators who would rather run a command or keep the setup in Terraform or Pulumi. All of it is optional.

| | By command or code | Still by hand |
| --- | --- | --- |
| **Google** | Enabling the APIs | The OAuth client, its secret and the consent screen: neither Terraform nor `gcloud` can create them |
| **Microsoft** | The registration, redirect addresses, permissions and admin consent | Nothing |

## Only the Google APIs

One command enables everything Janus can use in an existing project:

```bash
gcloud services enable calendar-json.googleapis.com tasks.googleapis.com \
  drive.googleapis.com sheets.googleapis.com docs.googleapis.com --project <project>
```

Leave out the second line's three APIs if you do not want [Google Drive](integrations.md#google-drive).

## The modules

The repository has two Terraform modules, `infra/modules/google` and `infra/modules/microsoft`. Terraform and Pulumi both use them; there is no second copy for Pulumi.

| Module | Input | Default | Effect |
| --- | --- | --- | --- |
| both | `base_url` | required | `JANUS_BASE_URL`, without a slash at the end |
| google | `project_id` | required | An existing project |
| google | `drive` | `true` | Also the Drive, Sheets and Docs APIs |
| microsoft | `sign_in_audience` | `AzureADMyOrg` | Who may sign in: this tenant, `AzureADMultipleOrgs`, or `AzureADandPersonalMicrosoftAccount` |
| microsoft | `tasks` | `false` | Also `Tasks.ReadWrite`, for [Microsoft To Do](integrations.md#microsoft-to-do) |
| microsoft | `send_mail` | `false` | Also `Mail.Send`, and `Chat.ReadWrite` together with `agent_tools` |
| microsoft | `agent_tools` | `false` | Also what [Microsoft 365 for the agent](integrations.md#microsoft-365-for-the-agent-instance-wide) needs |
| microsoft | `admin_consent` | `false` | Consents for the whole tenant; needs an administrator role |
| microsoft | `display_name` | `Janus` | The name on Microsoft's sign-in page |

Pulumi writes the names in camel case, such as `baseUrl`.

!!! note "You already have a registration"
    The Google module works on a project that is already set up. The Microsoft module stops when a registration with the same name exists. Import yours with `terraform import module.microsoft.azuread_application.janus /applications/<object id>`, or keep it and leave the module out.

## Sign in

Your own login is enough:

```bash
gcloud auth application-default login
gcloud services enable serviceusage.googleapis.com --project <project>
az login --allow-no-subscriptions
```

## Terraform

```bash
cd infra/examples/terraform
terraform init
terraform apply -var base_url=https://janus.example.org -var google_project=<project>
```

## Pulumi

The example is a Pulumi YAML program, so it needs no language or packages:

```bash
cd infra/examples/pulumi
pulumi install
pulumi stack init main
pulumi config set baseUrl https://janus.example.org
pulumi config set googleProject <project>
export USER_PROJECT_OVERRIDE=true GOOGLE_BILLING_PROJECT=<project>
pulumi up
```

In a program of your own, for example in TypeScript or Python, `pulumi package add hcl module <path to the module>` creates a typed package from the same module. Pulumi warns that it ignores `required_version`; that is harmless.

## Finish

1. Google: open the address in `google_next_step` (Pulumi: `googleNextStep`), create a client of type **Web application** with the shown redirect address, and list the shown scopes on the consent screen. Set `JANUS_GOOGLE_CLIENT_ID` and `JANUS_GOOGLE_CLIENT_SECRET`. Google shows the secret only once.
2. Microsoft: set the two values in `janus_environment` (Pulumi: `janusEnvironment`). There is no secret. With `send_mail`, see also [how Janus asks for it](integrations.md#connect-microsoft-per-user).
3. Restart Janus and connect the accounts in Settings → Connections.

The state file holds ids and addresses, but no secret. Keep the Google client secret out of it.
