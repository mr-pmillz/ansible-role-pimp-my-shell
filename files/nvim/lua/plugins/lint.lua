return {
  "mfussenegger/nvim-lint",
  opts = function(_, opts)
    local markdownlint = require("lint").linters["markdownlint-cli2"]
    opts.linters["markdownlint-cli2"] = require("lint.util").wrap(markdownlint, function(diagnostic)
      -- cli2 puts the rule ID in the message, e.g. "error MD013/line-length ...".
      if
        not diagnostic.message:match("^%l*%s*MD013%W")
        and not diagnostic.message:match("^%l*%s*MD022%W")
        and not diagnostic.message:match("^%l*%s*MD032%W")
      then
        return diagnostic
      end
    end)
  end,
}
