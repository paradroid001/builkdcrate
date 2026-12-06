cmake_minimum_required(VERSION 3.25)

project(ember_vault LANGUAGES CXX)

find_package(Curses REQUIRED)

add_executable(ember_vault main.cpp)
target_compile_features(ember_vault PRIVATE cxx_std_17)
target_include_directories(ember_vault PRIVATE ${CURSES_INCLUDE_DIRS})
target_link_libraries(ember_vault PRIVATE ${CURSES_LIBRARIES})

if(MSVC)
  target_compile_options(ember_vault PRIVATE /W4)
else()
  target_compile_options(ember_vault PRIVATE -Wall -Wextra -Wpedantic)
endif()

install(TARGETS ember_vault RUNTIME DESTINATION bin)
