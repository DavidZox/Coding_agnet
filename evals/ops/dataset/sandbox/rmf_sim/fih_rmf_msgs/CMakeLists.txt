cmake_minimum_required(VERSION 3.8)
project(fih_rmf_msgs)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)

# 只放 rmf_sim 用到的訊息（含巢狀的），定義照 amr_base/src/fih_rmf_msgs（commit 094b06383）原樣複製
rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/AllFleetStates.msg"
  "msg/AllocatorCommand.msg"
  "msg/CancelOverpendingTask.msg"
  "msg/CancelWorkPackage.msg"
  "msg/CurrentState.msg"
  "msg/DistributeBufferTask.msg"
  "msg/DistributeOverpendingTask.msg"
  "msg/DistributeProcessingTask.msg"
  "msg/DistributeRawTask.msg"
  "msg/DistributeRobotState.msg"
  "msg/DistributeUiState.msg"
  "msg/FleetStates.msg"
  "msg/HandshakeState.msg"
  "msg/OrchestratorUiState.msg"
  "msg/OvertimeSpan.msg"
  "msg/RobotState.msg"
  "msg/Sequence.msg"
  "msg/StaticOccupancy.msg"
  "msg/StationStep.msg"
  "msg/StationTask.msg"
  "msg/TaskExecutionFinished.msg"
  "msg/TrackedRobotState.msg"
  "msg/WorkItemStatus.msg"
  "msg/WorkPackage.msg"
  "msg/WorkPackageStatus.msg"
  "msg/WorkPackageStop.msg"
  "msg/YieldOrder.msg"
)

ament_package()
