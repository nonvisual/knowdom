# DEC-I347-navigation — Opt in to smaller Git and symbol lookups

2027-01-02 · Vladimir Fux · [#347](https://github.com/nonvisual/knowdom/issues/347) · [PR #348](https://github.com/nonvisual/knowdom/pull/348)

Repeated source and history reads consume context across workers. The maintainer
approved adding RTK and Serena to the development workflow after considering
native summaries alone and a global command hook. Use explicit RTK summaries
and three read-only Serena symbol tools in trusted checkouts. This keeps full
verification output available and leaves other projects and CI untouched.

The optional tools require local binaries and Serena may download language
servers and build indexes. Keep setup local, pin the direct tools and document
removal. Compressed results are navigation aids; always inspect the original
diff and logs for verification.
