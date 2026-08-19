/* macOS/clang compatibility shim: malloc.h doesn't exist on macOS,
   its declarations live in stdlib.h there. */
#include <stdlib.h>
