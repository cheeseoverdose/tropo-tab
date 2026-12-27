# libtropotab.so: Codec2 (the parts modes 1300 and 700C use), libwebp's encoder and decoder, and the filters of
# tropotab.c, for Python's ctypes. Built by Gradle for the tablet, and on a computer for the tests:
#   cmake -S app/src/main/cpp -B build/native && cmake --build build/native
cmake_minimum_required(VERSION 3.16)
project(tropotab C)
set(CMAKE_C_STANDARD 11)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

# libwebp: the library alone, none of its programs
foreach(o ANIM_UTILS CWEBP DWEBP GIF2WEBP IMG2WEBP VWEBP WEBPINFO WEBPMUX EXTRAS LIBWEBPMUX)
  set(WEBP_BUILD_${o} OFF CACHE BOOL "" FORCE)
endforeach()
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(WEBP_LINK_STATIC ON CACHE BOOL "" FORCE)
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../../../../third_party/libwebp ${CMAKE_BINARY_DIR}/libwebp EXCLUDE_FROM_ALL)

file(GLOB CODEC2 ${CMAKE_CURRENT_SOURCE_DIR}/codec2/*.c)
add_library(tropotab SHARED tropotab.c ${CODEC2})
target_include_directories(tropotab PRIVATE codec2 ${CMAKE_CURRENT_SOURCE_DIR}/../../../../third_party/libwebp/src)
target_compile_options(tropotab PRIVATE -O2 -fvisibility=hidden -Wno-unused-result)
target_link_libraries(tropotab PRIVATE webp m)
# Pages of 16 KB, for the newer tablets and phones that have them
target_link_options(tropotab PRIVATE -Wl,-z,max-page-size=16384 -Wl,--exclude-libs,ALL)
