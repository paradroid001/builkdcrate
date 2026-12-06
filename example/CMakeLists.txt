cmake_minimum_required(VERSION 3.25)

project(buildcrate_example LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_executable(hello hello.cpp)

if(CMAKE_SYSTEM_NAME STREQUAL "Emscripten")
  set_target_properties(hello PROPERTIES SUFFIX ".html")
elseif(CMAKE_SYSTEM_NAME STREQUAL "Windows")
  set_target_properties(hello PROPERTIES SUFFIX ".exe")
endif()

install(TARGETS hello RUNTIME DESTINATION .)
