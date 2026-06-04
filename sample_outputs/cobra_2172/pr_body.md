## Summary

The `SetOutput` and `Output` methods on `cobra.Command` carry deprecation
notices, but the `// Deprecated:` paragraph was not preceded by a blank comment
line (`// `). The [Go documentation spec](https://go.dev/doc/comment#paragraphs)
requires a blank line to start a new paragraph, so without it tools including
`pkg.go.dev` and `gopls` do not recognise the marker and the functions are not
rendered as deprecated in documentation or IDE hover text.

## Related Issue

Closes #2171

## Changes

- `command.go`: inserted a blank comment line (`// `) immediately before each
  `// Deprecated:` paragraph in the doc comments for `SetOutput` and `Output`
- No runtime behaviour is changed — this is a comment-only fix

## Testing

```bash
# Verify all existing tests still pass
go test ./...

# Check godoc renders the deprecation correctly
godoc -http=:6060 &
# Open http://localhost:6060/pkg/github.com/spf13/cobra/ and confirm
# SetOutput and Output are shown as deprecated
```

After the change, `pkg.go.dev` will also display the strikethrough deprecation
badge on the next index refresh.

## Notes

Two occurrences were fixed (`SetOutput` and `Output`). A full grep confirms
no other `// Deprecated:` lines in `command.go` are missing their blank line.
