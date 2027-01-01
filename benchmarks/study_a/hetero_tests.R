# Run heteroTests' two default tests, White's and Koenker's, on many tables.
# Called by hetero_tests.py:  Rscript hetero_tests.R <tables.csv> <p_values.csv>

NEEDED <- "0.17.0"
if (!requireNamespace("heteroTests", quietly = TRUE)) {
  stop("heteroTests is not installed. See benchmarks/README.md", call. = FALSE)
}
found <- as.character(utils::packageVersion("heteroTests"))
if (found != NEEDED) {
  stop("The study uses heteroTests ", NEEDED, ", but this is ", found, call. = FALSE)
}

files <- commandArgs(trailingOnly = TRUE)
rows <- utils::read.csv(files[1], colClasses = c(id = "character"))
tables <- split(rows[names(rows) != "id"], rows$id)

p_values <- lapply(names(tables), function(id) {
  table <- tables[[id]]
  model <- stats::lm(y ~ ., data = table)
  results <- heteroTests::runHeteroTests(model, table, use_cache = FALSE, progress = FALSE)
  if (!identical(sort(names(results)), c("koenker", "white"))) {
    stop("Table ", id, ": the default tests have changed", call. = FALSE)
  }
  for (name in names(results)) {
    # If a test fails, heteroTests can put another one in its place, under the same name.
    extras <- attr(results[[name]], "extras")
    if (!is.null(extras$fallback_strategy) || !is.null(extras$fallback_for)) {
      stop("Table ", id, ": another test was used instead of ", name, call. = FALSE)
    }
  }
  p <- c(results$white$p.value, results$koenker$p.value)
  if (length(p) != 2 || anyNA(p)) stop("Table ", id, ": a p-value is missing", call. = FALSE)
  data.frame(id = id, white = sprintf("%.17g", p[1]), koenker = sprintf("%.17g", p[2]))
})
utils::write.csv(do.call(rbind, p_values), files[2], row.names = FALSE, quote = FALSE)
