import { BrowserRouter, Routes, Route } from "react-router-dom";
import Home from "./pages/Home";
import WikiView from "./pages/WikiView";
import ChatView from "./pages/ChatView";
import FileView from "./pages/FileView";
import MapView from "./pages/MapView";
import CardsView from "./pages/CardsView";
import SymbolsView from "./pages/SymbolsView";
import CallsView from "./pages/CallsView";
import DiffView from "./pages/DiffView";
import HotspotsView from "./pages/HotspotsView";
import OwnersView from "./pages/OwnersView";
import AffectedTestsView from "./pages/AffectedTestsView";
import DataflowView from "./pages/DataflowView";
import CyclesView from "./pages/CyclesView";
import TestMapView from "./pages/TestMapView";
import DeadCodeView from "./pages/DeadCodeView";
import UnusedImportsView from "./pages/UnusedImportsView";
import UnusedDepsView from "./pages/UnusedDepsView";
import EnvVarsView from "./pages/EnvVarsView";
import DeadModulesView from "./pages/DeadModulesView";
import ExportsView from "./pages/ExportsView";
import RelativeImportsView from "./pages/RelativeImportsView";
import InheritanceView from "./pages/InheritanceView";
import ComplexityView from "./pages/ComplexityView";
import DuplicatesView from "./pages/DuplicatesView";
import CouplingView from "./pages/CouplingView";
import DocstringsView from "./pages/DocstringsView";
import AnnotationsView from "./pages/AnnotationsView";
import ExceptionsView from "./pages/ExceptionsView";
import TodosView from "./pages/TodosView";
import SecretsView from "./pages/SecretsView";
import DebuggersView from "./pages/DebuggersView";
import MutableDefaultsView from "./pages/MutableDefaultsView";
import UnsafeCallsView from "./pages/UnsafeCallsView";
import WeakHashesView from "./pages/WeakHashesView";
import IdentityComparisonsView from "./pages/IdentityComparisonsView";
import BlockingCallsView from "./pages/BlockingCallsView";
import CallCyclesView from "./pages/CallCyclesView";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/project/:id" element={<WikiView />} />
        <Route path="/project/:id/chat" element={<ChatView />} />
        <Route path="/project/:id/file/*" element={<FileView />} />
        <Route path="/project/:id/map" element={<MapView />} />
        <Route path="/project/:id/cards" element={<CardsView />} />
        <Route path="/project/:id/symbols" element={<SymbolsView />} />
        <Route path="/project/:id/calls" element={<CallsView />} />
        <Route path="/project/:id/diff" element={<DiffView />} />
        <Route path="/project/:id/hotspots" element={<HotspotsView />} />
        <Route path="/project/:id/owners" element={<OwnersView />} />
        <Route path="/project/:id/affected-tests" element={<AffectedTestsView />} />
        <Route path="/project/:id/dataflow" element={<DataflowView />} />
        <Route path="/project/:id/cycles" element={<CyclesView />} />
        <Route path="/project/:id/testmap" element={<TestMapView />} />
        <Route path="/project/:id/dead-code" element={<DeadCodeView />} />
        <Route path="/project/:id/unused-imports" element={<UnusedImportsView />} />
        <Route path="/project/:id/unused-deps" element={<UnusedDepsView />} />
        <Route path="/project/:id/env-vars" element={<EnvVarsView />} />
        <Route path="/project/:id/dead-modules" element={<DeadModulesView />} />
        <Route path="/project/:id/exports" element={<ExportsView />} />
        <Route path="/project/:id/relative-imports" element={<RelativeImportsView />} />
        <Route path="/project/:id/inheritance" element={<InheritanceView />} />
        <Route path="/project/:id/complexity" element={<ComplexityView />} />
        <Route path="/project/:id/duplicates" element={<DuplicatesView />} />
        <Route path="/project/:id/coupling" element={<CouplingView />} />
        <Route path="/project/:id/docstrings" element={<DocstringsView />} />
        <Route path="/project/:id/annotations" element={<AnnotationsView />} />
        <Route path="/project/:id/exceptions" element={<ExceptionsView />} />
        <Route path="/project/:id/todos" element={<TodosView />} />
        <Route path="/project/:id/secrets" element={<SecretsView />} />
        <Route path="/project/:id/debuggers" element={<DebuggersView />} />
        <Route path="/project/:id/mutable-defaults" element={<MutableDefaultsView />} />
        <Route path="/project/:id/unsafe-calls" element={<UnsafeCallsView />} />
        <Route path="/project/:id/weak-hashes" element={<WeakHashesView />} />
        <Route path="/project/:id/identity-comparisons" element={<IdentityComparisonsView />} />
        <Route path="/project/:id/blocking-calls" element={<BlockingCallsView />} />
        <Route path="/project/:id/call-cycles" element={<CallCyclesView />} />
      </Routes>
    </BrowserRouter>
  );
}
