# TMPX-1 driver review notes

This is a source-level learning review, not a MISRA C:2012 compliance result.
Only a qualified static-analysis tool and project-specific review can establish
compliance.

- **Rule 11.4, likely deviation:** the generated `TMP_*_REG` macros convert
  absolute integer addresses to pointers for memory-mapped access. The current
  driver uses the I2C HAL and does not dereference these macros, but the
  definitions may need a documented platform deviation if used.
- **Rule 15.5, advisory:** the driver functions have multiple return points.
  A project enforcing single-exit functions may ask for a different error-flow
  structure.
- **Loop review:** the DATA_READY polling loop is written as `for (;;)`; it
  does terminate on readiness or a 100 ms timeout, but a reviewer may prefer
  an explicit loop condition to make the bound more apparent during review.
- **Platform review:** the I2C device address and register-offset casts should
  be checked against the target HAL's required address convention and integer
  widths.

The driver uses fixed-width types, checks each I2C call, handles a null output
pointer, and applies an elapsed-time bound to readiness polling. The warning-
enabled C99 compile is clean; that does not replace MISRA analysis.
