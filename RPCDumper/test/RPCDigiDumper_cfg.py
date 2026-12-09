import FWCore.ParameterSet.Config as cms
from Configuration.ProcessModifiers.dd4hep_cff import dd4hep
from FWCore.ParameterSet.VarParsing import VarParsing

options = VarParsing("analysis")
options.register("geometry", "Configuration.Geometry.GeometryExtendedRun4D125Reco_cff",
                 VarParsing.multiplicity.singleton, VarParsing.varType.string,
                 "CMSSW reconstruction geometry module")
options.register("dumpIRPCDigi", False, VarParsing.multiplicity.singleton, VarParsing.varType.bool,
                 "Dump the optional IRPCDigiCollection")
options.register("dumpRPCDigiPhase2", False, VarParsing.multiplicity.singleton, VarParsing.varType.bool,
                 "Dump the optional RPCDigiPhase2Collection")
options.parseArguments()

process = cms.Process("DUMP", dd4hep) if "GeometryDD4hep" in options.geometry else cms.Process("DUMP")
process.load(options.geometry)
process.load("Geometry.RPCGeometryBuilder.rpcGeometry_cfi")

process.source = cms.Source(
    "PoolSource",
    fileNames=cms.untracked.vstring(options.inputFiles if options.inputFiles else "file:step2.root")
)
process.maxEvents = cms.untracked.PSet(input=cms.untracked.int32(options.maxEvents))

process.TFileService = cms.Service(
    "TFileService",
    fileName=cms.string(options.outputFile if options.outputFile else "digis.root")
)

process.rpcDigiDumper = cms.EDAnalyzer(
    "RPCDigiDumper",
    dumpRPCDigi=cms.bool(True),
    rpcDigiTag=cms.InputTag("simMuonRPCDigis"),

    dumpIRPCDigi=cms.bool(options.dumpIRPCDigi),
    irpcDigiTag=cms.InputTag("simMuonIRPCDigis"),

    dumpRPCDigiPhase2=cms.bool(options.dumpRPCDigiPhase2),
    rpcDigiPhase2Tag=cms.InputTag("simMuonRPCDigisPhase2"),
)

process.p = cms.Path(process.rpcDigiDumper)
