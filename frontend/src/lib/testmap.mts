export interface TestMapTestRef {
  path: string;
  symbols: string[];
}

export interface TestMapSource {
  path: string;
  tests: TestMapTestRef[];
}

export interface TestMapReport {
  root: string;
  sources: TestMapSource[];
  untested_sources: string[];
  unreferencing_tests: string[];
  counts: {
    test_files: number;
    reached_sources: number;
    untested_sources: number;
    unreferencing_tests: number;
  };
  error?: string;
}

export interface FilteredTestMap {
  sources: TestMapSource[];
  untested_sources: string[];
  unreferencing_tests: string[];
}

export function filterTestMap(report: TestMapReport, query: string): FilteredTestMap {
  const needle = query.trim().toLowerCase();
  if (!needle) {
    return {
      sources: report.sources.map((source) => ({ ...source, tests: source.tests.slice() })),
      untested_sources: report.untested_sources.slice(),
      unreferencing_tests: report.unreferencing_tests.slice(),
    };
  }
  const matches = (value: string) => value.toLowerCase().includes(needle);
  const sources = report.sources.flatMap((source) => {
    if (matches(source.path)) {
      return [{ path: source.path, tests: source.tests.slice() }];
    }
    const tests = source.tests.filter(
      (test) => matches(test.path) || test.symbols.some(matches),
    );
    return tests.length > 0 ? [{ path: source.path, tests }] : [];
  });
  return {
    sources,
    untested_sources: report.untested_sources.filter(matches),
    unreferencing_tests: report.unreferencing_tests.filter(matches),
  };
}
