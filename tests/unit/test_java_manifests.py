from __future__ import annotations

from pathlib import Path

from cryptaloom.core.enums import DependencyKind
from cryptaloom.discovery.walker import ENTRY_MANIFEST, classify_file
from cryptaloom.inventory.manifests import library_id_for_package, parse_manifest

MAVEN = """<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <parent>
    <groupId>com.example</groupId>
    <artifactId>parent</artifactId>
    <version>2.0.0</version>
  </parent>
  <artifactId>root</artifactId>
  <packaging>pom</packaging>
  <modules>
    <module>core</module>
    <module>web</module>
  </modules>
  <properties>
    <bc.version>1.78.1</bc.version>
  </properties>
  <dependencyManagement>
    <dependencies>
      <dependency>
        <groupId>org.bouncycastle</groupId>
        <artifactId>bcprov-jdk18on</artifactId>
        <version>${bc.version}</version>
      </dependency>
      <dependency>
        <groupId>org.junit.jupiter</groupId>
        <artifactId>junit-jupiter</artifactId>
        <version>5.10.2</version>
      </dependency>
    </dependencies>
  </dependencyManagement>
  <dependencies>
    <dependency>
      <groupId>org.bouncycastle</groupId>
      <artifactId>bcprov-jdk18on</artifactId>
    </dependency>
    <dependency>
      <groupId>org.junit.jupiter</groupId>
      <artifactId>junit-jupiter</artifactId>
      <scope>test</scope>
    </dependency>
    <dependency>
      <groupId>com.example</groupId>
      <artifactId>optional-lib</artifactId>
      <version>1.0</version>
      <optional>true</optional>
    </dependency>
  </dependencies>
  <profiles>
    <profile>
      <id>fips</id>
      <dependencies>
        <dependency>
          <groupId>org.bouncycastle</groupId>
          <artifactId>bc-fips</artifactId>
          <version>2.0.0</version>
        </dependency>
      </dependencies>
    </profile>
    </profiles>
</project>
"""

GRADLE = """
plugins {
    id 'java'
}

dependencies {
    implementation 'org.bouncycastle:bcprov-jdk18on:1.78.1'
    api("org.bouncycastle:bcpkix-jdk18on:1.78.1")
    testImplementation("org.junit.jupiter:junit-jupiter:5.10.2")
    implementation platform('org.springframework.boot:spring-boot-dependencies:3.2.0')
    implementation 'com.example:dynamic:1.+'
    implementation project(':core')
}
"""

GRADLE_LOCK = """# This is a Gradle generated file for dependency locking.
org.bouncycastle:bcprov-jdk18on:1.78.1=compileClasspath,runtimeClasspath
org.junit.jupiter:junit-jupiter:5.10.2=testCompileClasspath
empty=annotationProcessor
"""


def test_maven_pom_resolves_properties_management_scopes_and_profiles() -> None:
    parsed = parse_manifest("pom.xml", MAVEN)

    assert parsed.errors == []
    assert parsed.modules == ["core", "web"]
    bcrypt = next(item for item in parsed.records if item.name == "bcprov-jdk18on")
    assert bcrypt.version == "1.78.1"
    assert bcrypt.scope == "compile"
    assert bcrypt.kind is DependencyKind.DIRECT
    junit = next(item for item in parsed.records if item.name == "junit-jupiter")
    assert junit.version == "5.10.2"
    assert junit.scope == "test"
    optional = next(item for item in parsed.records if item.name == "optional-lib")
    assert optional.condition == "optional=true"
    profile = next(item for item in parsed.records if item.name == "bc-fips")
    assert profile.kind is DependencyKind.UNKNOWN
    assert profile.scope == "profile"
    assert profile.condition == "profile:fips"


def test_maven_pom_inherits_parent_group_and_version_and_rejects_dtd() -> None:
    module = """<project>
  <modelVersion>4.0.0</modelVersion>
  <parent><groupId>com.example</groupId><artifactId>root</artifactId><version>2.0.0</version></parent>
  <artifactId>core</artifactId>
  <dependencies>
    <dependency><groupId>org.bouncycastle</groupId><artifactId>bcprov-jdk18on</artifactId></dependency>
  </dependencies>
</project>"""
    module_parsed = parse_manifest("core/pom.xml", module)
    assert module_parsed.errors == []
    assert module_parsed.records[0].name == "bcprov-jdk18on"

    malicious = """<?xml version="1.0"?>
<!DOCTYPE project [<!ENTITY xxe SYSTEM "file:///c:/secret">]>
<project><modelVersion>4.0.0</modelVersion><artifactId>x</artifactId>
<dependencies><dependency><groupId>g</groupId><artifactId>a</artifactId>
<version>&xxe;</version></dependency></dependencies></project>"""
    rejected = parse_manifest("pom.xml", malicious)
    assert rejected.records == []
    assert rejected.errors


def test_gradle_groovy_and_kotlin_are_static_and_keep_ranges_unresolved() -> None:
    groovy = parse_manifest("build.gradle", GRADLE)
    records = {item.name: item for item in groovy.records}
    assert records["bcprov-jdk18on"].scope == "compile"
    assert records["bcpkix-jdk18on"].scope == "compile"
    assert records["junit-jupiter"].scope == "test"
    assert records["spring-boot-dependencies"].scope == "platform"
    assert records["dynamic"].version == "1.+"
    assert any("dynamic or a range" in warning for warning in groovy.warnings)

    kotlin = parse_manifest(
        "build.gradle.kts",
        'dependencies { implementation("org.bouncycastle:bcprov-jdk18on:1.78.1") }',
    )
    assert kotlin.errors == []
    assert kotlin.records[0].name == "bcprov-jdk18on"
    assert kotlin.records[0].scope == "compile"


def test_gradle_lockfile_entries_are_transitive_and_manifest_classified(tmp_path: Path) -> None:
    parsed = parse_manifest("gradle/dependency-locks/compileClasspath.lockfile", GRADLE_LOCK)
    assert parsed.errors == []
    assert len(parsed.records) == 2
    assert all(item.kind is DependencyKind.TRANSITIVE for item in parsed.records)
    assert parsed.records[0].scope == "lockfile"
    assert classify_file("gradle/dependency-locks/compileClasspath.lockfile") == (
        ENTRY_MANIFEST,
        None,
    )
    assert library_id_for_package("bcprov-jdk18on", "java") == "java.bouncycastle"


def test_maven_invalid_xml_and_missing_coordinates_are_explicit() -> None:
    invalid = parse_manifest("pom.xml", "<project><dependencies>")
    assert invalid.errors
    assert "invalid Maven POM XML" in invalid.errors[0]
    assert invalid.records == []

    missing = parse_manifest(
        "pom.xml",
        """<project><modelVersion>4.0.0</modelVersion><artifactId>x</artifactId>
        <dependencies><dependency><artifactId>no-group</artifactId></dependency></dependencies>
        </project>""",
    )
    assert missing.records == []
    assert any("without groupId/artifactId" in warning for warning in missing.warnings)
