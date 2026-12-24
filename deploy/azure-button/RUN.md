# Checking a deployment from the button

After the button's deployment has succeeded, these read-only checks say that what runs is this release's: the template,
the images, the jobs and the app. Each is one Azure CLI command; `<resource group>` is the group deployed into,
`<name>` the form's name (`onetraceconsole` by default), and `<deployment>` the portal's own deployment name
(`CustomDeployment-…`, from `az deployment group list --resource-group <resource group>`).

The CLI returns a deployment's fields under `properties` and a deployment script's at the top level (`outputs`,
`provisioningState`); a script's log comes as a list, `{"value": [{"log": …}]}`.

## 1. The template is this release's

    az deployment group show --resource-group <resource group> --name <deployment> --query properties.templateHash --output tsv

It must equal `metadata._generator.templateHash` in this folder's `mainTemplate.json`. A different hash is another
template, loaded from another folder or another release: nothing below then says anything about this one.

## 2. The deployment succeeded

    az deployment group show --resource-group <resource group> --name <deployment> --query properties.provisioningState --output tsv

`Succeeded`.

## 3. The images are the release's

    az deployment-scripts show --resource-group <resource group> --name <name>-images --query outputs.fingerprints --output json

Each fingerprint, `console` and `dbRole`, must equal the one in `release.json` for that image. An empty answer is a
failed read, not a match.

## 4. The jobs ran

    az deployment-scripts show-log --resource-group <resource group> --name <name>-start-jobs --query "value[0].log" --output tsv

Three lines end `: Succeeded`, one for each job (the role job, init-store, the index job). An empty answer is a failed
read.

## 5. The app answers

    az deployment group show --resource-group <resource group> --name <deployment> --query properties.outputs.appUrl.value --output tsv

Its `/readyz` answers 200. The first account is then made as `BUTTON.md` says.
