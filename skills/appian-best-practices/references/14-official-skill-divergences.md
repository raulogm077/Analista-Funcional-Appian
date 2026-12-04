# Official Appian skill — where it departs from the documentation

> Read this before the first write of a session through a design MCP, with the official Appian skill
> ([`appian/dev-mcp-skills`](https://github.com/appian/dev-mcp-skills/)) loaded. That skill owns the
> mechanics of the MCP and is required for writing (SKILL.md, *Tools*). This page lists the points where
> its guidance does not match `docs.appian.com`, so you know which one to follow. **The documentation
> wins over both skills** (SKILL.md, *Which Source Wins*).
>
> Checked against the skill shipped in the DevMCP bundle 26.9.5 (build 20261026-140102) and the 26.9
> documentation; the markers, again against build 20261116-162817, and the *Decimal input* row against the 26.10
> documentation. Appian updates that skill often: if the installed skill no longer says what a row
> attributes to it, the row is obsolete — ignore it and tell the user, who decides whether to update this page.

---

## 1. Statements the documentation contradicts

Follow the "Do" column. The file named is where the official skill says it.

| Topic | The official skill says | The documentation says | Do |
|---|---|---|---|
| One query or several | Query once and derive the subsets in memory: hold one result and split it (open vs closed) with `where()` rather than querying again (`expressions.md`, `query-record-type-patterns.md`) | Query only the rows and fields you use and filter at the source; independent queries in separate local variables evaluate in parallel | Filter in the query and size the batch to what is displayed or processed; split in memory only a small set that is already loaded (doc 05 §2, doc 04 §7) |
| `choose()` | Listed as not to be used (`function-reference.md`) | Current function; evaluates only the chosen option. `a!match()` is offered as the more flexible alternative | Prefer `a!match()` in new code; `choose()` is valid where an index is the natural key (doc 04 §4) |
| Audit field names | `createdBy` / `createdAt` / `modifiedBy` / `modifiedAt` (`data-modeling.md`) | The default fields are `createdBy`, `createdOn`, `modifiedBy`, `modifiedOn` | Use Appian's names unless the project's convention says otherwise (doc 01 §3.4) |
| Record list | Not an interface type: embed a custom grid in a dashboard; a native Record List page is rare (`appian-workflow-patterns.md`) | A current feature: shown as a site or Tempo page, or through a records-powered grid | Record List page by default; a grid in an interface when the list falls short (doc 09 §1.3) |
| Where rules, interfaces and constants get security | Only from the application's default role map (`security.md`) | They inherit from their rule folder by default | Secure the folder; the result matches because generated folders carry the same groups (doc 06 §3) |
| Record action security | Expressions decide who runs a record action (`security.md`, *Where Role Checks Apply*); `record-types.md` names Views and Actions security only as one more gate | Security rules first; a security expression for complex conditions or legacy record types | Through the MCP the field is `visibilityExpr`; keep its logic as simple as a rule would be (doc 06 §5.3) |
| Destructive button | Solid + Negative (`button-instructions.md`, `ui-patterns.md`) | Ghost + Negative; at most one Solid button per interface | Ghost + Negative, with a confirmation (doc 02 §4.9) |
| Saving inside `a!forEach()` | Saves into `local!list[fv!index]` (`sail.md` example) | Components must save into `fv!item` | `fv!item` (doc 02 §4.3) |
| Rows per page | 10–25 typical (`grid-field-instructions.md`) | 5–10 when the grid shares the page, 50 when it is alone, 25 if unsure | The documentation's figures (doc 02 §5.6) |
| Formatting amounts | Decimal values display with `dollar()` (`interfaces.md`; also in the examples of `grid-field-instructions.md` and `patterns/kpis.md`) | `dollar()` is deprecated; `a!currency()` localizes the amount for the user's locale | `a!currency()` with the ISO code (doc 02 §10.3) |
| Wizard step style | Vertical from 4 steps; Minimal for mobile (`wizard-layout-instructions.md`) | Vertical with more than five steps or labels too long for a horizontal milestone; Minimal for one or two steps | The documentation's thresholds (doc 02 §4.6) |
| Decimal input | `a!decimalField` does not exist: use `a!floatingPointField` (`component-reference.md`; also *Real names* in SKILL.md and the DECIMAL row of `interfaces.md`) | ⓥ From 26.10, `a!decimalField` stores Decimal Precise (default) or Decimal Floating (`decimalType`); `a!floatingPointField` is deprecated | On 26.10 or later, `a!decimalField` with the `decimalType` of the field it saves into (doc 01 §8); `a!floatingPointField` only before 26.10 |

## 2. Conventions of the official skill this guide narrows

The documentation doesn't settle these; this guide's criterion applies, and the official skill's
mechanics still do.

- **Write inline or in a process.** Its test is whether an update process already exists
  (`write-records-patterns.md`), and its plan review asks that every form have a backing process model
  (`change-planning.md`). Decide by what the write needs instead — doc 03 §8.
- **A button that starts a process to save a record.** Documented for unattended work; to create or
  edit a record with a form, use a record action — doc 00, *Process*.
- **Reference tables.** Its fixed four-field shape with `isActive` suits a static lookup; reference data
  whose validity period matters takes `startDate`/`endDate` — doc 01 §4.3.
- **Audit fields only on primary entities.** A table read by a scheduled incremental sync needs its Last
  Modified field whatever kind of table it is — doc 01 §3.4.
- **Relationship names.** It derives them from the foreign key field; the documentation asks for the
  related record type's name. They coincide in the simple case; with several relationships to the same
  record type, name each by its role — doc 01 §4.2.
- **Retrying a failed write.** It retries once after a timeout or a 500 (`change-review.md`). Before
  that retry, re-read or list whether the first attempt persisted: a `create` that timed out may have
  created the object — SKILL.md, *Red Flags*; doc 11 §2.
- **Completing mandatory steps without asking.** The reverse side of a relationship or the relationship
  of a user field belong to the object being built: completing them is not working outside the agreed
  scope. If one of them touches an object the issue freezes or leaves to another one (`construccion/<U>/ISS-nn.md`),
  stop and ask — SKILL.md, *Discovering Project Context*.
- **Listing a type before creating an object.** A collision check, not the exploration this skill warns
  against — SKILL.md, *Discovering Project Context*.

## 3. Dev MCP behaviour the official skill does not cover

Only when you see the symptom; the normal path doesn't change (the prefix check is the exception, one call).
*Seen* is the DevMCP bundle build where it happened. If the symptom no longer appears, the row is obsolete:
drop it and tell the user.

| Symptom | Do | Seen |
|---|---|---|
| `createApplication` fails with a 500 ("Duplicate names for public and team groups … are not allowed") and the application exists, empty, without its default groups and folders | The prefix was used by an application with another name. Choose another. To check one beforehand: `listObjects` with `query` = the prefix finds its `<prefix> Users` and `<prefix> Administrators` groups (`listGroups` needs an application) | 20261116-162817 |
| `insertRecordData` into a group-type field wants the group's numeric ID; the group's name or UUID is stored wrong without an error (the name as empty, the UUID as -2147483647) | Take the ID from `getGroup` or `listGroups` (`groupId`, returned with build 20261116-162817; with 20261103-144057 only `validateExpression` with `{1,2}[tointeger(cons!X)]` showed it, in its error). Read the rows back after inserting | 20261116-162817 |
| `createInterface` refuses an `a!recordLink`: the record type "has no summary view. Record links will not work until the record type has a summary view" (`validateExpression` refuses it too from build 20261103-144057) | The record type needs its summary view first. If another issue creates it, that is an order dependency: stop and ask | 20261116-162817 |
| The spec asks for *Default (All Other Users)* on an object; `getObjectSecurity` returns it as `defaultRole` (e.g. `"no access"`; only on content objects such as folders and constants), but `updateObjectSecurity` has no field to set it | Read it and compare it with the spec; if it differs, report it for a person in Designer | 20261116-162817 |
| `runAllInterfaceTestCases` fails on an interface with a records `a!gridField` ("Could not find variable 'flow!userFilterSetData'") although `testInterface` renders it, also on the default case that `createInterface` creates from `testInputs` | Seen with one records grid. Don't offer that saved test case as coverage: test the logic in rules with test cases and the screen in QA. Report an existing one as not evaluable (it shows red in Designer) and ask before removing it | 20261116-162817 |
| After `updateExpressionRuleTestCase` a case lost its inputs, its assertion went back to `NO_ERRORS`, or the UUIDs no longer resolve; the degraded case may still pass (with build 20261103-144057 it did; with 20261116-162817 it failed for lack of parameters) | The update replaces the whole case: send it complete (every input, the assertion and its type, the description), not only what changes. Every write renews the UUIDs of all the rule's cases (the tool's description says so): use the UUID the write returns for that case and re-list by name for the others. After writing, check `inputs` and `assertionType`, not only that the run passes. The expected result is `test!output = …`; `fv!output` is refused with a 400 | 20261116-162817 |
| After `createExpressionRule` (or `createInterface`) with `testInputs` the object has a test case you didn't create («Test Case 1», default, `NO_ERRORS`), and running its cases counts one more | It is where Appian keeps the default test values: leave it. It only proves the rule doesn't fail, so it doesn't count as coverage of a criterion just by existing: a criterion about what the rule returns needs a case with `EXPECTED_OUTPUT` or `RESULT_ASSERTIONS` | 20261116-162817 |
| `listProcessInstances` returns a `total` that depends on `limit` and `offset` (7 instances: `limit` 3 gives `total` 5), so paging by the first `total` misses instances (with build 20261019-134534 instances were also missing). The order changes between builds: grouped by execution engine with 20261026-140102 and 20261116-162817, newest-first by `startTime` with 20261103-144057 | Page with a large `limit` until `items` comes back empty; don't trust `total` or the order. An instance's absence still doesn't prove the process didn't run: check the effect (the data it writes, `listProcessEvents` of an instance, the mailbox) | 20261116-162817 |
| A record list column from a related record is refused: `updateRecordType` returns success, drops it and reports it only in `listColumnErrors`. A real-time custom record field as a list column is refused too: a 400 by name, and by UUID success, dropped and reported only in `listColumnErrors` | Not available through the MCP. Read `listColumns` and `listColumnErrors` after the update. The design stays: a person adds the column in Designer (say which, in the delivery); don't swap the record list for an interface only because of this | 20261116-162817 |
| On a record type created through the Dev MCP with a `DOCUMENT` field, `getRecordType` and `listRecordTypeRelationships` don't return the relationship to the Document record type (`SYSTEM_RECORD_TYPE_DOCUMENT`) that Designer creates when that field is added (seen on one record type; reread with build 20261116-162817, its creation not retested). Managing documents needs no other setting: Appian generates the record type's folder ([Manage documents with records](https://docs.appian.com/suite/help/latest/manage-docs-with-records.html)) | Add the relationship with `addRecordTypeRelationship` if the design reads the document's properties (name, size) through it. Reading the record type doesn't prove the folder or the upload: the QA uploads as each role | 20261103-144057 |
| `validateDesignObjects` gives a HIGH lint finding, `sysrule.designGuidance.recordType.unrecognizedFieldReference`, on record types with a MANY_TO_ONE relationship to another custom record type, and doesn't say which field or expression (seen on three record types of one application; in a reversible test it appeared on adding that relationship and on nothing else: security rules, hidden views or the relationship to the system User record type didn't raise it). With build 20261116-162817 it is still there on two of those record types, and it did not appear when the same kind of relationship was added to two record types created with that build on existing tables (`createTable=False`) | Possibly spurious, not confirmed: UUIDs that resolve don't prove every reference or expression is valid. Don't drop the relationship to silence it; the delivery keeps it as a finding to diagnose, for a person to look at in Designer (gate 1 of `10`), not as accepted | 20261116-162817 |
| `listRecordData` returns no rows of a record type that has data (a reference record type without record-level security does return its rows) | The Dev MCP account is subject to record-level security like any user (Appian applies it "everywhere the record type is used", queries included): empty is not "no data". Before concluding there are none, look as a user of the profile (SAIL CLI with their account) or say that the MCP account can't see them | 20261116-162817 |
| `validateDesignObjects` gives MEDIUM `sysrule.securityWarning.duplicateRoleMapEntryWarning` ("Duplicate role map entry detected"; "Duplicate entries detected" with build 20261116-162817) on interfaces and expression rules created with `appUuid`, and `getObjectSecurity` shows no group twice | Seen in two applications: the object had its application's groups directly, with the same roles its folder gives it by inheritance. Consistent with `createInterface` "applies the app's default security" (inferred, not tested by removing them; `getObjectSecurity` doesn't show the duplicate). Check that groups and roles match the design, on the object and on its folder: if they are the same with the same role, it's redundant, say so in the report. Appian applies the highest level of a duplicated entry, so a different role can raise access: review it, don't ignore the warning in general | 20261116-162817 |

---

## Sources

- [a!queryRecordType() — pagingInfo](https://docs.appian.com/suite/help/latest/fnc_system_queryrecordtype.html#using-the-paginginfo-parameter)
- [Query Performance Best Practices](https://docs.appian.com/suite/help/latest/query-best-practices.html)
- [Using a!forEach() with interface components](https://docs.appian.com/suite/help/latest/fnc_looping_a_foreach.html#using-aforeach-with-interface-components)
- [choose() — Evaluation order](https://docs.appian.com/suite/help/latest/fnc_logical_choose.html#evaluation-order)
- [Create a record type — Review the default fields](https://docs.appian.com/suite/help/latest/create-record-data-source.html#review-the-default-fields)
- [Record list](https://docs.appian.com/suite/help/latest/record-list.html#what-is-a-record-list)
- [Object security — Security inheritance](https://docs.appian.com/suite/help/latest/object-security.html#security-inheritance)
- [Record Action Security — Security expression](https://docs.appian.com/suite/help/latest/record-action-security.html#security-expression)
- [Process model object — Process model security](https://docs.appian.com/suite/help/latest/process-model-object.html#prodlink-security)
- [Buttons — Position](https://docs.appian.com/suite/help/latest/sail/ux-buttons.html#position)
- [Grids — Batch size](https://docs.appian.com/suite/help/latest/sail/ux-grids.html#batch-size)
- [dollar() — deprecated](https://docs.appian.com/suite/help/latest/fnc_text_dollar.html) · [a!currency()](https://docs.appian.com/suite/help/latest/fnc_text_currency.html)
- [Wizard layout — Selecting a wizard style](https://docs.appian.com/suite/help/latest/sail/ux-wizard-layout.html#selecting-a-wizard-style)
- [Record-Level Security](https://docs.appian.com/suite/help/latest/record-level-security.html)
- [Object security — Warnings](https://docs.appian.com/suite/help/latest/object-security.html#warnings)
