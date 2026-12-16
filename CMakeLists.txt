# Installs the yarpmanager applications. The server is not built: it runs from this folder.

cmake_minimum_required(VERSION 3.16)
project(yarp-web-teleop LANGUAGES NONE)

find_package(YARP 4.1 REQUIRED)

yarp_configure_external_installation(${PROJECT_NAME})

add_subdirectory(app)
