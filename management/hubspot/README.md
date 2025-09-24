### Note:
Hubspot requires an app to be created to manage client secrets and scopes.

### Getting started
Install hubspot cli
```console
npm i -g @hubspot/cli
```

Setup personal token
```console
hs account auth
```

Create a project
```console
hs project create
```

Customize app settings in `project_dir/app-hsmeta.json`

Change to created project dir and run
```console
hs project upload
```

Now client id and secret can be taken from hubspot dashboard
