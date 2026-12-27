# Contributing to DDLSim-Lab

We love your input! We want to make contributing to this project as easy and transparent as possible, whether it's:
- Reporting a bug
- Discussing the current state of the code
- Submitting a fix
- Proposing new features
- Becoming a maintainer

## We Develop with GitHub
We use GitHub to host code, to track issues and feature requests, as well as accept pull requests.

## Report bugs using GitHub's issues
We use GitHub issues to track public bugs. Report a bug by opening a new issue; it's that easy!

## Pull Requests
1. Fork the repo and create your branch from `main`.
2. If you've added code that should be tested, add tests.
3. If you've changed APIs, update the documentation.
4. Ensure the test suite passes.
5. Make sure your code lints.
6. Issue that pull request!

## License
By contributing, you agree that your contributions will be licensed under its MIT License.

## Run the checks locally

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Tests that need namespaces, root or XDP are skipped where the host cannot run them.
CI runs them on a root runner.

## Good first contributions

New fault scenarios, custom topologies, partitions between selected nodes, dashboard
improvements and results from your own hardware (include the run directory).
