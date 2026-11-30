# Fail if any of LIBS references a soft-float routine or a float libc call.
#   cmake -DNM=<nm> -DLIBS=<a.a;b.a> -P check_no_float.cmake
set(soft_float
    "__(add|sub|mul|div|neg|eq|ne|lt|le|gt|ge|unord|cmp)(sf|df|tf)[23]"
    "__fix(uns)?(sf|df|tf)(si|di|ti)"
    "__float(un)?(si|di|ti)(sf|df|tf)"
    "__extend(sf|df)(df|tf)2"
    "__trunc(df|tf)(sf|df)2")
set(float_libc
    "(strtof|strtod|atof|sqrtf?|powf?|expf?|logf?|sinf?|cosf?|fabsf?|floorf?|ceilf?|roundf?)")
string(JOIN "|" any ${soft_float} ${float_libc})

set(found "")
foreach(lib ${LIBS})
    execute_process(COMMAND ${NM} -u ${lib} OUTPUT_VARIABLE undef RESULT_VARIABLE rc)
    if(NOT rc EQUAL 0)
        message(FATAL_ERROR "nm failed on ${lib}")
    endif()
    string(REGEX MATCHALL "[^\n]*U (${any})\n" hits "${undef}\n")
    foreach(h ${hits})
        get_filename_component(name ${lib} NAME)
        string(STRIP "${h}" h)
        list(APPEND found "${name}: ${h}")
    endforeach()
endforeach()

if(found)
    string(JOIN "\n  " msg ${found})
    message(FATAL_ERROR "floating point in the application:\n  ${msg}\n"
                        "See workspace/docs/firmware-guidelines.md, \"Numbers\".")
endif()
message(STATUS "no floating point in: ${LIBS}")
