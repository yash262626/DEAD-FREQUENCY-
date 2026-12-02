#include "Player/DFPlayerCharacter.h"

#include "AI/DFListenerController.h"
#include "EngineUtils.h"

#include "Animation/AnimSequence.h"
#include "Camera/CameraComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Components/CapsuleComponent.h"
#include "Components/SpotLightComponent.h"
#include "DeadFrequency.h"
#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "InputAction.h"
#include "InputMappingContext.h"
#include "InputModifiers.h"
#include "Kismet/GameplayStatics.h"
#include "Player/DFInteractable.h"
#include "Radio/DFRadioComponent.h"
#include "Settings/DFGameUserSettings.h"
#include "Story/DFStorySubsystem.h"

ADFPlayerCharacter::ADFPlayerCharacter()
{
	PrimaryActorTick.bCanEverTick = true;

	GetCapsuleComponent()->InitCapsuleSize(34.f, 88.f);
	UCharacterMovementComponent* MoveComp = GetCharacterMovement();
	MoveComp->MaxWalkSpeed = WalkSpeed;
	MoveComp->MaxWalkSpeedCrouched = CrouchSpeed;
	MoveComp->NavAgentProps.bCanCrouch = true;
	MoveComp->BrakingDecelerationWalking = 1600.f;
	BaseEyeHeight = EyeHeight - 88.f;
	CrouchedEyeHeight = (EyeHeight - 88.f) * 0.55f;

	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(GetCapsuleComponent());
	Camera->SetRelativeLocation(FVector(0.f, 0.f, EyeHeight - 88.f));
	Camera->bUsePawnControlRotation = true;
	Camera->SetFieldOfView(75.f);

	// the torch: hot core inside a wider spill, shadowed, scattering in the volumetric fog
	Torch = CreateDefaultSubobject<USpotLightComponent>(TEXT("Torch"));
	Torch->SetupAttachment(Camera);
	Torch->SetRelativeLocation(FVector(30.f, 12.f, -11.f));
	Torch->SetIntensityUnits(ELightUnits::Lumens);
	Torch->SetIntensity(0.f);
	Torch->SetLightColor(FLinearColor(1.f, 0.95f, 0.85f));
	Torch->SetInnerConeAngle(10.f);
	Torch->SetOuterConeAngle(28.f);
	Torch->SetAttenuationRadius(2200.f);
	Torch->SetVolumetricScatteringIntensity(1.6f);
	Torch->SetCastShadows(true);

	Radio = CreateDefaultSubobject<UDFRadioComponent>(TEXT("Radio"));

	// first-person rig: authored with the eye at the origin looking along Blender -Y, which imports as +Y, so the
	// arms are yawed -90 degrees onto the camera's +X
	auto MakeFP = [this](const TCHAR* Name, USceneComponent* Parent) -> USkeletalMeshComponent*
	{
		USkeletalMeshComponent* C = CreateDefaultSubobject<USkeletalMeshComponent>(Name);
		C->SetupAttachment(Parent);
		C->SetOnlyOwnerSee(true);
		C->SetCastShadow(false);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetReceivesDecals(false);
		return C;
	};
	FPArms = MakeFP(TEXT("FPArms"), Camera);
	FPArms->SetRelativeRotation(FRotator(0.f, -90.f, 0.f));
	FPRadio = MakeFP(TEXT("FPRadio"), FPArms);
	FPTorch = MakeFP(TEXT("FPTorch"), FPArms);
	ArmsMesh = TSoftObjectPtr<USkeletalMesh>(FSoftObjectPath(TEXT("/Game/DeadFrequency/FirstPerson/SK_FP_Arms.SK_FP_Arms")));
	RadioMesh = TSoftObjectPtr<USkeletalMesh>(FSoftObjectPath(TEXT("/Game/DeadFrequency/FirstPerson/SK_FP_HX7.SK_FP_HX7")));
	TorchMesh = TSoftObjectPtr<USkeletalMesh>(FSoftObjectPath(TEXT("/Game/DeadFrequency/FirstPerson/SK_FP_Flashlight.SK_FP_Flashlight")));

	bUseControllerRotationYaw = true;
}

void ADFPlayerCharacter::BeginPlay()
{
	Super::BeginPlay();
	BuildInput();
	ApplySettings();
	SetupFirstPerson();
	SettingsHandle = UDFGameUserSettings::OnApplied.AddUObject(this, &ADFPlayerCharacter::ApplySettings);
}

void ADFPlayerCharacter::EndPlay(const EEndPlayReason::Type Reason)
{
	UDFGameUserSettings::OnApplied.Remove(SettingsHandle);
	Super::EndPlay(Reason);
}

void ADFPlayerCharacter::ApplySettings()
{
	const UDFGameUserSettings* S = UDFGameUserSettings::GetDFSettings();
	if (!S)
	{
		return;
	}
	Camera->SetFieldOfView(FMath::Clamp(S->FieldOfView, 60.f, 100.f));
	LookScale = FMath::Clamp(S->LookSensitivity, 0.1f, 4.f);
	bInvertY = S->bInvertY;
	bToggleCrouch = S->bToggleCrouch;
	// brightness is exposure compensation on the player camera: 0.5-1.5 maps to -1 EV .. +0.58 EV
	FPostProcessSettings& PP = Camera->PostProcessSettings;
	PP.bOverride_AutoExposureBias = true;
	PP.AutoExposureBias = FMath::Log2(FMath::Clamp(S->Brightness, 0.5f, 1.5f));
	PP.bOverride_FilmGrainIntensity = true;
	PP.FilmGrainIntensity = S->bFilmGrain ? 0.18f : 0.f;
}

// ------------------------------------------------------------------------------------------------ input (in code)

void ADFPlayerCharacter::BuildInput()
{
	if (Mapping)
	{
		return;
	}
	Mapping = NewObject<UInputMappingContext>(this, TEXT("IMC_Player"));
	auto MakeAction = [this](const TCHAR* Name, EInputActionValueType Type) -> UInputAction*
	{
		UInputAction* Action = NewObject<UInputAction>(this, FName(Name));
		Action->ValueType = Type;
		Actions.Add(FName(Name), Action);
		return Action;
	};
	auto Map = [this](UInputAction* Action, FKey Key, bool bNegate = false, bool bSwizzle = false) -> FEnhancedActionKeyMapping&
	{
		FEnhancedActionKeyMapping& M = Mapping->MapKey(Action, Key);
		if (bSwizzle)
		{
			UInputModifierSwizzleAxis* Swizzle = NewObject<UInputModifierSwizzleAxis>(this);
			Swizzle->Order = EInputAxisSwizzle::YXZ;
			M.Modifiers.Add(Swizzle);
		}
		if (bNegate)
		{
			M.Modifiers.Add(NewObject<UInputModifierNegate>(this));
		}
		return M;
	};

	UInputAction* MoveAction = MakeAction(TEXT("IA_Move"), EInputActionValueType::Axis2D);
	Map(MoveAction, EKeys::W, false, true);
	Map(MoveAction, EKeys::S, true, true);
	Map(MoveAction, EKeys::A, true);
	Map(MoveAction, EKeys::D);
	Map(MoveAction, EKeys::Gamepad_Left2D);

	UInputAction* LookAction = MakeAction(TEXT("IA_Look"), EInputActionValueType::Axis2D);
	FEnhancedActionKeyMapping& Mouse = Mapping->MapKey(LookAction, EKeys::Mouse2D);
	UInputModifierNegate* NegateY = NewObject<UInputModifierNegate>(this);
	NegateY->bX = false;
	NegateY->bZ = false;
	Mouse.Modifiers.Add(NegateY);
	Map(LookAction, EKeys::Gamepad_Right2D);

	UInputAction* SprintAction = MakeAction(TEXT("IA_Sprint"), EInputActionValueType::Boolean);
	Map(SprintAction, EKeys::LeftShift);
	Map(SprintAction, EKeys::Gamepad_LeftThumbstick);

	UInputAction* CrouchAction = MakeAction(TEXT("IA_Crouch"), EInputActionValueType::Boolean);
	Map(CrouchAction, EKeys::LeftControl);
	Map(CrouchAction, EKeys::C);
	Map(CrouchAction, EKeys::Gamepad_FaceButton_Right);

	UInputAction* LeanAction = MakeAction(TEXT("IA_Lean"), EInputActionValueType::Axis1D);
	Map(LeanAction, EKeys::Q, true);
	Map(LeanAction, EKeys::E);
	Map(LeanAction, EKeys::Gamepad_LeftShoulder, true);
	Map(LeanAction, EKeys::Gamepad_RightShoulder);

	UInputAction* InteractAction = MakeAction(TEXT("IA_Interact"), EInputActionValueType::Boolean);
	Map(InteractAction, EKeys::F);
	Map(InteractAction, EKeys::LeftMouseButton);
	Map(InteractAction, EKeys::Gamepad_FaceButton_Bottom);

	UInputAction* TorchAction = MakeAction(TEXT("IA_Torch"), EInputActionValueType::Boolean);
	Map(TorchAction, EKeys::T);
	Map(TorchAction, EKeys::MiddleMouseButton);
	Map(TorchAction, EKeys::Gamepad_FaceButton_Top);

	UInputAction* RadioAction = MakeAction(TEXT("IA_Radio"), EInputActionValueType::Boolean);
	Map(RadioAction, EKeys::R);
	Map(RadioAction, EKeys::RightMouseButton);
	Map(RadioAction, EKeys::Gamepad_FaceButton_Left);

	UInputAction* WheelAction = MakeAction(TEXT("IA_TuneWheel"), EInputActionValueType::Axis1D);
	Map(WheelAction, EKeys::MouseWheelAxis);

	UInputAction* TuneKeys = MakeAction(TEXT("IA_Tune"), EInputActionValueType::Axis1D);
	Map(TuneKeys, EKeys::Right);
	Map(TuneKeys, EKeys::Left, true);
	Map(TuneKeys, EKeys::Gamepad_DPad_Right);
	Map(TuneKeys, EKeys::Gamepad_DPad_Left, true);
}

void ADFPlayerCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	BuildInput();

	if (const APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		if (UEnhancedInputLocalPlayerSubsystem* Sub = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(PC->GetLocalPlayer()))
		{
			Sub->AddMappingContext(Mapping, 0);
		}
	}
	UEnhancedInputComponent* Input = Cast<UEnhancedInputComponent>(PlayerInputComponent);
	if (!Input)
	{
		UE_LOG(LogDeadFrequency, Error, TEXT("Player: Enhanced Input is not the input component class (Config/DefaultInput.ini)"));
		return;
	}
	Input->BindAction(Actions[TEXT("IA_Move")], ETriggerEvent::Triggered, this, &ADFPlayerCharacter::Move);
	Input->BindAction(Actions[TEXT("IA_Move")], ETriggerEvent::Completed, this, &ADFPlayerCharacter::Move);
	Input->BindAction(Actions[TEXT("IA_Look")], ETriggerEvent::Triggered, this, &ADFPlayerCharacter::Look);
	Input->BindAction(Actions[TEXT("IA_Sprint")], ETriggerEvent::Started, this, &ADFPlayerCharacter::SprintOn);
	Input->BindAction(Actions[TEXT("IA_Sprint")], ETriggerEvent::Completed, this, &ADFPlayerCharacter::SprintOff);
	Input->BindAction(Actions[TEXT("IA_Crouch")], ETriggerEvent::Started, this, &ADFPlayerCharacter::CrouchOn);
	Input->BindAction(Actions[TEXT("IA_Crouch")], ETriggerEvent::Completed, this, &ADFPlayerCharacter::CrouchOff);
	Input->BindAction(Actions[TEXT("IA_Lean")], ETriggerEvent::Triggered, this, &ADFPlayerCharacter::LeanInput);
	Input->BindAction(Actions[TEXT("IA_Lean")], ETriggerEvent::Completed, this, &ADFPlayerCharacter::LeanStop);
	Input->BindAction(Actions[TEXT("IA_Interact")], ETriggerEvent::Started, this, &ADFPlayerCharacter::InteractPressed);
	Input->BindAction(Actions[TEXT("IA_Torch")], ETriggerEvent::Started, this, &ADFPlayerCharacter::TorchPressed);
	Input->BindAction(Actions[TEXT("IA_Radio")], ETriggerEvent::Started, this, &ADFPlayerCharacter::RadioPressed);
	Input->BindAction(Actions[TEXT("IA_TuneWheel")], ETriggerEvent::Triggered, this, &ADFPlayerCharacter::TuneStep);
	Input->BindAction(Actions[TEXT("IA_Tune")], ETriggerEvent::Started, this, &ADFPlayerCharacter::TuneStep);
	Input->BindAction(Actions[TEXT("IA_Tune")], ETriggerEvent::Triggered, this, &ADFPlayerCharacter::TuneHeld);
	Input->BindAction(Actions[TEXT("IA_Tune")], ETriggerEvent::Completed, this, &ADFPlayerCharacter::TuneReleased);
}

void ADFPlayerCharacter::Move(const FInputActionValue& Value)
{
	MoveInput = (bLocked || IsInHiding()) ? FVector2D::ZeroVector : Value.Get<FVector2D>();
}

void ADFPlayerCharacter::Look(const FInputActionValue& Value)
{
	if (bLocked)
	{
		return;
	}
	const FVector2D Axis = Value.Get<FVector2D>() * LookScale;
	AddControllerYawInput(Axis.X);
	AddControllerPitchInput(bInvertY ? -Axis.Y : Axis.Y);
}

void ADFPlayerCharacter::CrouchOn(const FInputActionValue& Value)
{
	if (bLocked || IsInHiding())
	{
		return;
	}
	if (bToggleCrouch && bIsCrouched)
	{
		UnCrouch();
	}
	else
	{
		Crouch();
	}
}

void ADFPlayerCharacter::CrouchOff(const FInputActionValue& Value)
{
	if (!bToggleCrouch)
	{
		UnCrouch();
	}
}

void ADFPlayerCharacter::InteractPressed(const FInputActionValue& Value)
{
	if (bLocked)
	{
		return;
	}
	if (IsInHiding())
	{
		ExitHiding();
		return;
	}
	if (AActor* Target = FocusActor.Get())
	{
		IDFInteractable::Execute_Interact(Target, this);
		if (!bFPRadioUp)
		{
			PlayFPOnce(TEXT("Interact"));
		}
	}
}

void ADFPlayerCharacter::TorchPressed(const FInputActionValue& Value)
{
	if (bLocked || !bHasTorch)
	{
		return;
	}
	const UGameInstance* GI = GetGameInstance();
	UDFStorySubsystem* Story = GI ? GI->GetSubsystem<UDFStorySubsystem>() : nullptr;
	if (!bTorchOn && TorchBattery <= 0.f && !(Story && Story->Count(TEXT("battery")) > 0))
	{
		return;                                          // "Flashlight cell is dead."
	}
	bTorchOn = !bTorchOn;
	if (!bFPRadioUp)
	{
		PlayFPOnce(TEXT("Torch_Toggle"));
	}
	if (TorchClickSound)
	{
		UGameplayStatics::PlaySoundAtLocation(this, TorchClickSound, GetActorLocation());
	}
	ReportNoise(2.f, TEXT("Click"));
}

void ADFPlayerCharacter::RadioPressed(const FInputActionValue& Value)
{
	if (!bLocked)
	{
		Radio->Toggle();
	}
}

void ADFPlayerCharacter::TuneStep(const FInputActionValue& Value)
{
	if (!bLocked)
	{
		Radio->Tune(Value.Get<float>());
	}
}

void ADFPlayerCharacter::TuneHeld(const FInputActionValue& Value)
{
	Radio->SetTuneHeld(bLocked ? 0.f : Value.Get<float>());
}

void ADFPlayerCharacter::TuneReleased(const FInputActionValue& Value)
{
	Radio->SetTuneHeld(0.f);
}

// ------------------------------------------------------------------------------------------------ per frame

void ADFPlayerCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (bDead)
	{
		return;
	}
	HurtCooldown = FMath::Max(0.f, HurtCooldown - DeltaSeconds);
	SprintRecent = FMath::Max(0.f, SprintRecent - DeltaSeconds);

	// movement relative to where the player looks
	if (!MoveInput.IsNearlyZero())
	{
		const FRotator Yaw(0.f, GetControlRotation().Yaw, 0.f);
		AddMovementInput(FRotationMatrix(Yaw).GetUnitAxis(EAxis::X), MoveInput.Y);
		AddMovementInput(FRotationMatrix(Yaw).GetUnitAxis(EAxis::Y), MoveInput.X);
	}

	// sprint and stamina
	bSprinting = bSprintHeld && MoveInput.Y > 0.2f && !bIsCrouched && !bWinded && !bLocked && !IsInHiding();
	if (bSprinting)
	{
		SprintRecent = 3.f;
		Stamina -= DeltaSeconds * 16.f;
		if (Stamina <= 0.f)
		{
			Stamina = 0.f;
			bWinded = true;
		}
	}
	else
	{
		Stamina = FMath::Min(100.f, Stamina + DeltaSeconds * (MoveInput.Size() > 0.1f ? 9.f : 15.f));
		if (bWinded && Stamina > 30.f)
		{
			bWinded = false;
		}
	}
	GetCharacterMovement()->MaxWalkSpeed = bSprinting ? SprintSpeed : WalkSpeed;

	// lean: the head slides 42 cm and rolls 12.6 degrees
	Lean = FMath::FInterpTo(Lean, IsInHiding() ? 0.f : LeanTarget, DeltaSeconds, 8.f);
	// BaseEyeHeight is relative to the capsule centre; ACharacter switches it to CrouchedEyeHeight while crouched
	Camera->SetRelativeLocation(FVector(0.f, Lean * 42.f, BaseEyeHeight));
	if (AController* C = GetController())
	{
		FRotator R = C->GetControlRotation();
		R.Roll = Lean * 12.6f;
		C->SetControlRotation(R);
	}

	// torch: a cell lasts 260 s; replaced from the inventory; it flickers when the cell is low
	float TargetLumens = 0.f;
	if (bTorchOn)
	{
		TorchBattery -= DeltaSeconds * (100.f / 260.f);
		if (TorchBattery <= 0.f)
		{
			const UGameInstance* GI = GetGameInstance();
			UDFStorySubsystem* Story = GI ? GI->GetSubsystem<UDFStorySubsystem>() : nullptr;
			if (Story && Story->Take(TEXT("battery")))
			{
				TorchBattery = 100.f;
			}
			else
			{
				TorchBattery = 0.f;
				bTorchOn = false;
			}
		}
		TargetLumens = 900.f * (TorchBattery > 12.f ? 1.f : FMath::FRandRange(0.5f, 1.f));
	}
	Torch->SetIntensity(FMath::Lerp(Torch->Intensity, TargetLumens, 0.4f));

	Footsteps(DeltaSeconds);
	UpdateInteraction();
	UpdateFirstPerson(DeltaSeconds);
}

// ------------------------------------------------------------------------------------------------ first person

void ADFPlayerCharacter::SetupFirstPerson()
{
	if (USkeletalMesh* M = ArmsMesh.LoadSynchronous())
	{
		FPArms->SetSkeletalMeshAsset(M);
	}
	if (USkeletalMesh* M = RadioMesh.LoadSynchronous())
	{
		FPRadio->SetSkeletalMeshAsset(M);
	}
	if (USkeletalMesh* M = TorchMesh.LoadSynchronous())
	{
		FPTorch->SetSkeletalMeshAsset(M);
	}
	if (!FPArms->GetSkeletalMeshAsset())
	{
		UE_LOG(LogTemp, Warning, TEXT("First-person arms not found (%s): run Tools/build_slice.py"), *ArmsMesh.ToString());
		return;
	}
	FPRadio->SetLeaderPoseComponent(FPArms);
	FPTorch->SetLeaderPoseComponent(FPArms);
	static const TCHAR* Names[] = { TEXT("Idle"), TEXT("Walk"), TEXT("Sprint"), TEXT("Radio_Raise"), TEXT("Radio_Tune"),
		TEXT("Radio_Lower"), TEXT("Torch_Toggle"), TEXT("Interact") };
	for (const TCHAR* Name : Names)
	{
		const FSoftObjectPath Path(FString::Printf(TEXT("%s/A_FP_%s.A_FP_%s"), *FPAnimFolder, Name, Name));
		if (UAnimSequence* Anim = Cast<UAnimSequence>(Path.TryLoad()))
		{
			FPClips.Add(FName(Name), Anim);
		}
	}
	FPArms->SetAnimationMode(EAnimationMode::AnimationSingleNode);
	PlayFP(TEXT("Idle"), true);
}

void ADFPlayerCharacter::PlayFP(FName Clip, bool bLoop, float Rate)
{
	if (Clip == FPCurrent && bLoop)
	{
		FPArms->SetPlayRate(Rate);
		return;
	}
	const TObjectPtr<UAnimSequence>* Anim = FPClips.Find(Clip);
	if (!Anim || !*Anim)
	{
		return;
	}
	FPArms->PlayAnimation(*Anim, bLoop);
	FPArms->SetPlayRate(Rate);
	FPCurrent = Clip;
}

void ADFPlayerCharacter::PlayFPOnce(FName Clip)
{
	const TObjectPtr<UAnimSequence>* Anim = FPClips.Find(Clip);
	if (!Anim || !*Anim)
	{
		return;
	}
	PlayFP(Clip, false);
	FPOneShotLeft = (*Anim)->GetPlayLength();
}

void ADFPlayerCharacter::UpdateFirstPerson(float DeltaSeconds)
{
	if (!FPArms->GetSkeletalMeshAsset())
	{
		return;
	}
	FPRadio->SetVisibility(Radio && Radio->bHasRadio);
	FPTorch->SetVisibility(bHasTorch);

	// the receiver comes up to the eye while it is on
	const bool bWantUp = Radio && Radio->bOn;
	if (bWantUp != bFPRadioUp)
	{
		bFPRadioUp = bWantUp;
		PlayFPOnce(bWantUp ? FName(TEXT("Radio_Raise")) : FName(TEXT("Radio_Lower")));
	}
	if (FPOneShotLeft > 0.f)
	{
		FPOneShotLeft -= DeltaSeconds;
	}
	if (FPOneShotLeft <= 0.f)
	{
		const float Speed = GetVelocity().Size2D();
		if (bFPRadioUp)
		{
			PlayFP(TEXT("Radio_Tune"), true);
		}
		else if (Speed > 380.f)
		{
			PlayFP(TEXT("Sprint"), true, FMath::Clamp(Speed / SprintSpeed, 0.7f, 1.3f));
		}
		else if (Speed > 30.f)
		{
			PlayFP(TEXT("Walk"), true, FMath::Clamp(Speed / WalkSpeed, 0.5f, 1.4f));
		}
		else
		{
			PlayFP(TEXT("Idle"), true);
		}
	}

	// the beam leaves the torch model's lens, along its barrel (bones prop_r at the tail, prop_r_beam at the lens)
	if (bHasTorch && FPArms->GetBoneIndex(TEXT("prop_r_beam")) != INDEX_NONE)
	{
		const FVector Lens = FPArms->GetBoneLocation(TEXT("prop_r_beam"));
		const FVector Tail = FPArms->GetBoneLocation(TEXT("prop_r"));
		const FVector Dir = (Lens - Tail).GetSafeNormal();
		if (!Dir.IsNearlyZero())
		{
			Torch->SetWorldLocationAndRotation(Lens + Dir * 2.f, Dir.Rotation());
		}
	}
}

void ADFPlayerCharacter::Footsteps(float DeltaSeconds)
{
	const float Speed = GetVelocity().Size2D();
	if (Speed < 50.f || !GetCharacterMovement()->IsMovingOnGround())
	{
		return;
	}
	StepDistance += Speed * DeltaSeconds;
	if (StepDistance > (bSprinting ? 230.f : 190.f))
	{
		StepDistance = 0.f;
		float Loud = bSprinting ? 12.5f : (bIsCrouched ? 1.3f : 5.f);
		if (bInWater)
		{
			Loud *= 1.5f;
		}
		if (FootstepSound)
		{
			UGameplayStatics::PlaySoundAtLocation(this, FootstepSound, GetActorLocation(), bIsCrouched ? 0.35f : (bSprinting ? 1.f : 0.6f));
		}
		ReportNoise(Loud, TEXT("Step"));
	}
}

void ADFPlayerCharacter::ReportNoise(float LoudMetres, FName Kind)
{
	// story sequences can make the player quieter or louder (Godot noise_mult, footsteps only)
	DFReportNoise(GetWorld(), GetActorLocation(), Kind == TEXT("Step") ? LoudMetres * NoiseMultiplier : LoudMetres, this, Kind);
}

void ADFPlayerCharacter::UpdateInteraction()
{
	AActor* Found = nullptr;
	FText Prompt;
	if (!bLocked && !IsInHiding())
	{
		const FVector Start = Camera->GetComponentLocation();
		const FVector End = Start + Camera->GetForwardVector() * 270.f;
		FHitResult Hit;
		FCollisionQueryParams Params(SCENE_QUERY_STAT(DFInteract), false, this);
		if (GetWorld()->LineTraceSingleByChannel(Hit, Start, End, ECC_Visibility, Params))
		{
			AActor* A = Hit.GetActor();
			if (A && A->GetClass()->ImplementsInterface(UDFInteractable::StaticClass()))
			{
				Prompt = IDFInteractable::Execute_GetPrompt(A, this);
				if (!Prompt.IsEmpty())
				{
					Found = A;
				}
			}
		}
	}
	else if (IsInHiding())
	{
		Prompt = NSLOCTEXT("DeadFrequency", "ComeOut", "Come out");
	}
	FocusActor = Found;
	if (!Prompt.EqualTo(CurrentPrompt))
	{
		CurrentPrompt = Prompt;
		OnPromptChanged.Broadcast(CurrentPrompt);
	}
}

// ------------------------------------------------------------------------------------------------ hiding, harm

void ADFPlayerCharacter::EnterHiding(AActor* Spot)
{
	if (!Spot || !Spot->GetClass()->ImplementsInterface(UDFHidingSpot::StaticClass()))
	{
		return;
	}
	PreHide = GetActorTransform();
	HidingSpot = Spot;
	UnCrouch();
	bTorchOn = false;
	const FTransform Eye = IDFHidingSpot::Execute_GetEyeTransform(Spot);
	SetActorLocation(Eye.GetLocation() - FVector(0.f, 0.f, Camera->GetRelativeLocation().Z));
	if (AController* C = GetController())
	{
		C->SetControlRotation(Eye.Rotator());
	}
	GetCharacterMovement()->DisableMovement();
	ReportNoise(4.f, TEXT("Door"));
	// if it was watching when the door closed, the hiding place is no secret
	for (TActorIterator<ADFListenerController> It(GetWorld()); It; ++It)
	{
		It->PlayerHid(Spot);
	}

	// the Listener checks the places you use most (Godot: G.flags["m_hide_<uid>"])
	if (const UGameInstance* GI = GetGameInstance())
	{
		if (UDFStorySubsystem* Story = GI->GetSubsystem<UDFStorySubsystem>())
		{
			const FName Key(*(TEXT("m_hide_") + IDFHidingSpot::Execute_GetHidingId(Spot).ToString()));
			Story->SetFlag(Key, Story->GetFlag(Key) + 1);
		}
	}
}

void ADFPlayerCharacter::ExitHiding()
{
	if (!IsInHiding())
	{
		return;
	}
	HidingSpot = nullptr;
	SetActorTransform(PreHide);
	GetCharacterMovement()->SetMovementMode(MOVE_Walking);
	ReportNoise(4.f, TEXT("Door"));
}

void ADFPlayerCharacter::Hurt(float Amount)
{
	if (bDead || HurtCooldown > 0.f)
	{
		return;
	}
	HurtCooldown = 1.5f;
	Health -= Amount;
	if (Health <= 0.f)
	{
		Health = 0.f;
		bDead = true;
		bTorchOn = false;
		GetCharacterMovement()->DisableMovement();
		OnDied.Broadcast();
	}
}
