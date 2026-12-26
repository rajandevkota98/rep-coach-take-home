from setuptools import find_namespace_packages, setup

setup(
    name="rep_coach",
    version="0.1.0",
    packages=find_namespace_packages(include=["rep_coach*"]),
    python_requires=">=3.12",
)
