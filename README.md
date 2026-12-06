## BUILDCRATE
A collection of build tools and a build dashboard

## Building the container
```
cd <buildcrate directory>
docker build -t buildcrate -f docker/Dockerfile .
```

This devcontainer contains build tools - gcc, cmake, and others, to be used by other projects. These projects would mount their source code into the container and use FastAPI endpoints to configure project properties and build parameters and configure workflows to be able to run builds via cmake, make, and other build tools for various platforms.

The FastAPI build bridge source is in `buildctrl`. JSON endpoints are under `/api/`, and dashboard pages are under `/dashboard/`.

`GET /api/` returns the current tool snapshot as JSON. `GET /dashboard/` renders the same snapshot as a lightweight Jinja HTML dashboard. The snapshot covers compilation, build, documentation, and runtime-testing tools.

Tools and additional installation roots are configured in `buildctrl/tool_catalog.json`. Availability is refreshed on each request, and an alternate catalog can be selected with `BUILDCTRL_TOOL_CATALOG`. Extra colon-separated search directories can be supplied through `BUILDCTRL_TOOL_SEARCH_PATH`.
