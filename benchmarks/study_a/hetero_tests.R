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

# The study compares these two tests, so a version with other defaults must stop the run.
defaults <- eval(formals(heteroTests::runHeteroTests)$tests)
if (!identical(sort(defaults), c("koenker", "white"))) {
  stop("The default tests have changed", call. = FALSE)
}

files <- commandArgs(trailingOnly = TRUE)
rows <- utils::read.csv(files[1], colClasses = c(id = "character"))
tables <- split(rows[names(rows) != "id"], rows$id)

run_tests <- function(table) {
  model <- stats::lm(y ~ ., data = table)
  results <- heteroTests::runHeteroTests(model, table, use_cache = FALSE, progress = FALSE)
  for (name in defaults) {
    # If a test fails, heteroTests can put another one in its place, under the same name.
    extras <- attr(results[[name]], "extras")
    if (!is.null(extras$fallback_strategy) || !is.null(extras$fallback_for)) {
      stop("another test was used instead of ", name, call. = FALSE)
    }
  }
  p <- c(results$white$p.value, results$koenker$p.value)
  if (length(p) != 2 || anyNA(p)) stop("a p-value is missing", call. = FALSE)
  data.frame(white = sprintf("%.17g", p[1]), koenker = sprintf("%.17g", p[2]), error = NA)
}

# One bad table must not stop the rest. The error is written down and scored as a failure.
answers <- lapply(names(tables), function(id) {
  answer <- tryCatch(run_tests(tables[[id]]), error = function(problem) {
    message <- gsub("[[:space:]]+", " ", conditionMessage(problem))
    data.frame(white = NA, koenker = NA, error = paste("heteroTests:", message))
  })
  cbind(id = id, answer)
})
utils::write.csv(do.call(rbind, answers), files[2], row.names = FALSE)
