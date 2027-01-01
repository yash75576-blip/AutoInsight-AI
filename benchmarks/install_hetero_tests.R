# Installs heteroTests from CRAN into your own R library. Run once:  Rscript install_hetero_tests.R

library_folder <- Sys.getenv("R_LIBS_USER")
dir.create(library_folder, recursive = TRUE, showWarnings = FALSE)
install.packages("heteroTests", lib = library_folder, repos = "https://cloud.r-project.org")
cat("heteroTests", as.character(packageVersion("heteroTests", lib.loc = library_folder)), "\n")
