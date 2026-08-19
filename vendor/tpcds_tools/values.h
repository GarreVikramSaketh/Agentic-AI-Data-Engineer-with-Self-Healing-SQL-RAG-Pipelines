/* macOS/clang compatibility shim for the legacy Unix values.h header,
   which TPC-DS's porting.h expects but which doesn't exist on macOS. */
#ifndef AIDE_VALUES_H_SHIM
#define AIDE_VALUES_H_SHIM
#include <limits.h>
#include <float.h>

#ifndef MAXINT
#define MAXINT INT_MAX
#endif
#ifndef MAXLONG
#define MAXLONG LONG_MAX
#endif
#ifndef MAXSHORT
#define MAXSHORT SHRT_MAX
#endif
#ifndef MAXDOUBLE
#define MAXDOUBLE DBL_MAX
#endif
#ifndef MINDOUBLE
#define MINDOUBLE DBL_MIN
#endif
#ifndef MAXFLOAT
#define MAXFLOAT FLT_MAX
#endif
#ifndef BITSPERBYTE
#define BITSPERBYTE 8
#endif

#endif
