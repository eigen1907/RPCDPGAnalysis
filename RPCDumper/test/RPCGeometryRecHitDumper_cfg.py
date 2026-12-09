import FWCore.ParameterSet.Config as cms
from Configuration.ProcessModifiers.dd4hep_cff import dd4hep
from FWCore.ParameterSet.VarParsing import VarParsing

options = VarParsing("analysis")
options.register(
    "geometryFile", "geometry.csv", VarParsing.multiplicity.singleton, VarParsing.varType.string,
    "Path to the geometry CSV",
)
options.register(
    "geometry", "", VarParsing.multiplicity.singleton, VarParsing.varType.string,
    "CMSSW DD4hep reconstruction geometry module",
)
options.parseArguments()
if not options.geometry:
    raise ValueError("Set geometry=<CMSSW DD4hep reconstruction geometry module>")

process = cms.Process("DUMP", dd4hep)
process.load(options.geometry)
process.load("Geometry.RPCGeometryBuilder.rpcGeometry_cfi")

if options.inputFiles:
    process.load("SimGeneral.TrackingAnalysis.simHitTPAssociation_cfi")
    process.source = cms.Source("PoolSource", fileNames=cms.untracked.vstring(options.inputFiles))
    process.maxEvents = cms.untracked.PSet(input=cms.untracked.int32(options.maxEvents))
    process.TFileService = cms.Service("TFileService", fileName=cms.string(options.outputFile))
    process.simHitTPAssocProducer.simHitSrc = cms.VInputTag(cms.InputTag("g4SimHits", "MuonRPCHits"))
    process.simHitTPAssocProducer.trackingParticleSrc = cms.InputTag("mix", "MergedTrackTruth")
    process.rpcRecHitDumper = cms.EDAnalyzer(
        "RPCRecHitDumper",
        dumpRPCRecHit=cms.bool(True),
        dumpRPCRecHitPhase2=cms.bool(False),
    )
    process.p = cms.Path(process.simHitTPAssocProducer + process.rpcRecHitDumper)
else:
    process.source = cms.Source("EmptySource")
    process.maxEvents = cms.untracked.PSet(input=cms.untracked.int32(1))
    process.rpcGeometryDumper = cms.EDAnalyzer(
        "RPCGeometryDumper",
        outputFileName=cms.untracked.string(options.geometryFile),
    )
    process.p = cms.Path(process.rpcGeometryDumper)
