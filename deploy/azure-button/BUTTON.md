[Deploy to Azure](https://portal.azure.com/#create/Microsoft.Template/uri/https%3A%2F%2Fraw.githubusercontent.com%2Fshamiksaharcciit-oss%2Fonetrace-console%2Fv1.3.0%2Fdeploy%2Fazure-button%2FmainTemplate.json/createUIDefinitionUri/https%3A%2F%2Fraw.githubusercontent.com%2Fshamiksaharcciit-oss%2Fonetrace-console%2Fv1.3.0%2Fdeploy%2Fazure-button%2FcreateUiDefinition.json)

The button deploys this release's template, at the tag v1.3.0:

- `mainTemplate.json`, sha256 `f9e80b772297915231d401888a66d6c0ba4981cbd4096d3bd04258fb2a1ea134`
- `createUiDefinition.json`, sha256 `464fefd3bd7918f3585f133b4743bbe58591afa7ebd0e41b58ca9c3234357cb1`

## Sign-in

The console signs people in with its own accounts (local sign-in), and every session is a viewer. Entra ID sign-in
is set up by the Azure guide's own steps (an app registration); the button doesn't make one. The form's PostgreSQL
admin group is the database server's Entra administrator, not the console's sign-in. The form asks for the
PostgreSQL admin group's display name and the PostgreSQL admin group's object id.

## The first account

The deployment holds no account. Make the first one in a replica: open a shell in it,

    az containerapp exec --name <name>-app --resource-group <resource group> --command sh

then, at the replica's prompt,

    python -c "import getpass,sys; sys.stdout.write(getpass.getpass('password: ') + '\n')" | onetrace-console admin create <account>

The password is typed at the prompt, never on a command line.
