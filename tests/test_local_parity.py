"""aif-kh645.178 (kit-docs' scout, then a read of the app): the local-store lint restated the app's query and action
rules by hand and refused forms local-store.md, form.md and list.md document. Each documented form must lint clean;
each misuse the app's decoder or LocalQuery rejects must lint as an error (LocalQueryModel.swift, LocalQuery.swift,
LocalSpan.swift, LocalSourceManager.resolve, TokenContext at CAR-TER integ/b25)."""
from carterkit import local

SOURCE = {"type": "local", "namespace": "t",
          "collections": {"books": {"fields": {"title": "string", "pages": "integer", "started": "date",
                                               "finished": "date", "tags": "json", "lent": "bool"}}}}
_, SCHEMA = local.lint_source(SOURCE)
FIELDS = local.fields_for(SCHEMA, "books")


def stage(**st):
    return [f for f in local.lint_stage(st, FIELDS) if f[0] in ("error", "warn")]


def op(**a):
    return [f for f in local.lint_op({"method": "local", "collection": "books", **a}, SCHEMA) if f[0] in ("error", "warn")]


def errors(found):
    return [m for sev, m in found if sev == "error"]


# ── aggregate: span (local-store.md "span") and distinct over a date bucket ───────────────────────────────────────

def test_span_from_one_date_field_to_another_is_an_aggregate():
    assert stage(aggregate={"op": "span", "field": "started", "to": "finished"}) == []
    assert stage(aggregate={"op": "span", "field": "started"}) == []


def test_span_wants_date_fields_and_no_grouping():
    assert errors(stage(aggregate={"op": "span", "field": "pages"}))                       # span needs a date field
    assert errors(stage(aggregate={"op": "span", "field": "started", "to": "title"}))      # span.to needs a date field
    assert errors(stage(aggregate={"op": "span"}))                                         # span needs a field
    assert errors(stage(groupBy="title", aggregate={"op": "span", "field": "started"}))    # not a group aggregate


def test_to_is_only_for_span_and_bucket_only_for_distinct():
    assert errors(stage(aggregate={"op": "max", "field": "started", "to": "finished"}))
    assert errors(stage(aggregate={"op": "count", "bucket": "day"}))


def test_distinct_days_with_any_entry():
    assert stage(aggregate={"op": "distinct", "field": "finished", "bucket": "day"}) == []
    assert errors(stage(aggregate={"op": "distinct", "field": "title", "bucket": "day"}))     # needs a date field
    assert errors(stage(aggregate={"op": "distinct", "field": "finished", "bucket": "fortnight"}))


# ── groupBy: range, fill and two levels (local-store.md "groupBy") ─────────────────────────────────────────────────

def test_the_documented_groupby_forms_lint_clean():
    assert stage(groupBy={"range": ["started", "finished"], "bucket": "day"}) == []
    assert stage(groupBy={"range": ["started", "finished"], "bucket": "day",
                          "fill": {"from": "{{startOfYear}}", "to": "{{today}}"}}) == []
    assert stage(groupBy={"field": "finished", "bucket": "month", "fill": True},
                 aggregate={"op": "sum", "field": "pages"}) == []
    assert stage(groupBy=[{"field": "finished", "bucket": "week"}, "title"],
                 aggregate={"op": "max", "field": "pages"}) == []


def test_groupby_misuse_the_app_refuses():
    assert errors(stage(groupBy={"range": ["started", "finished"]}))                         # range needs a bucket
    assert errors(stage(groupBy={"range": ["started", "finished"], "bucket": "day", "field": "title"}))
    assert errors(stage(groupBy={"field": "title", "fill": True}))                           # fill needs a date bucket
    assert errors(stage(groupBy=[["title", "lent"], "lent"]))                                # at most two levels
    assert errors(stage(groupBy=["title"]))                                                  # [primary, "series"]


# ── actions: a form's whole draft, a list row's item, and the tokens the app fills ─────────────────────────────────

def test_a_form_submits_its_whole_draft():
    assert op(op="insert", set="{{form}}") == []                                     # form.md
    assert op(op="update", id="{{selected}}", set="{{form}}") == []


def test_a_list_row_names_its_item():
    assert op(op="delete", id="{{item.id}}") == []                                   # list.md
    assert op(op="insert", set={"title": "{{form.title}}", "pages": "{{item.pages}}"}) == []


def test_label_and_id_are_not_tokens_the_app_fills():
    assert errors(op(op="insert", set={"title": "{{label}}"}))
    assert errors(op(op="delete", id="{{id}}"))


def test_a_set_that_is_neither_an_object_nor_one_token_is_refused():
    assert errors(op(op="insert", set="title"))
    assert errors(op(op="insert", set="{{form}} and more"))
