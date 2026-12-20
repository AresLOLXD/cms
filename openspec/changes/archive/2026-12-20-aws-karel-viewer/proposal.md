## Why

The fork installs the `cms_rekarel` language plugin, and its sources are shown
without colour in the AWS viewer. Submissions reach the viewer as `.kcode`,
whose syntax (Java-like or Pascal-like) only the content tells.

## What Changes

- The AWS viewer colours `.kj` files as Java and `.kp` files as Pascal.
- A `.kcode` file is coloured as Java when its text declares `class program`,
  and as Pascal otherwise. The same applies to the diff of two submissions.
- Karel's own words (in Spanish) get no colour: there is no Karel grammar.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `aws-code-viewer`: Karel sources are coloured.

## Impact

`cms/server/admin/static/aws_utils.js` and its test. No new library.
