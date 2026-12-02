#include "AI/DFListenerCharacter.h"

#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Components/CapsuleComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Kismet/GameplayStatics.h"
#include "Player/DFPlayerCharacter.h"
#include "Radio/DFRadioComponent.h"

ADFListenerCharacter::ADFListenerCharacter()
{
	PrimaryActorTick.bCanEverTick = true;
	AIControllerClass = ADFListenerController::StaticClass();
	AutoPossessAI = EAutoPossessAI::PlacedInWorldOrSpawned;

	GetCapsuleComponent()->InitCapsuleSize(40.f, 115.f);
	bUseControllerRotationYaw = false;
	UCharacterMovementComponent* Move = GetCharacterMovement();
	Move->bOrientRotationToMovement = true;
	Move->RotationRate = FRotator(0.f, 240.f, 0.f);
	Move->MaxWalkSpeed = 150.f;
	Move->NavAgentProps.bCanCrouch = true;          // vents

	// SK_Listener faces +Y after import (like the Unreal mannequin) with its feet at the origin
	GetMesh()->SetRelativeLocationAndRotation(FVector(0.f, 0.f, -115.f), FRotator(0.f, -90.f, 0.f));
	GetMesh()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	BodyMesh = TSoftObjectPtr<USkeletalMesh>(FSoftObjectPath(TEXT("/Game/DeadFrequency/Characters/Listener/SK_Listener.SK_Listener")));
}

void ADFListenerCharacter::BeginPlay()
{
	Super::BeginPlay();
	if (!GetMesh()->GetSkeletalMeshAsset())
	{
		if (USkeletalMesh* M = BodyMesh.LoadSynchronous())
		{
			GetMesh()->SetSkeletalMeshAsset(M);
		}
	}
	if (!GetMesh()->GetSkeletalMeshAsset() || GetMesh()->GetAnimInstance())
	{
		return;                                     // no art yet, or a Blueprint drives it with an Animation Blueprint
	}
	static const TCHAR* Names[] = { TEXT("Idle"), TEXT("Walk"), TEXT("Stalk"), TEXT("Run"), TEXT("Crawl"),
		TEXT("Listen"), TEXT("Attack"), TEXT("Drag") };
	for (const TCHAR* Name : Names)
	{
		const FSoftObjectPath Path(FString::Printf(TEXT("%s/A_Listener_%s.A_Listener_%s"), *AnimFolder, Name, Name));
		if (UAnimSequence* Anim = Cast<UAnimSequence>(Path.TryLoad()))
		{
			Clips.Add(FName(Name), Anim);
		}
	}
	GetMesh()->SetAnimationMode(EAnimationMode::AnimationSingleNode);
	PlayClip(TEXT("Idle"), true);
}

void ADFListenerCharacter::PlayClip(FName Clip, bool bLoop, float Rate)
{
	if (Clip == CurrentClip && bLoop)
	{
		GetMesh()->SetPlayRate(Rate);
		return;
	}
	const TObjectPtr<UAnimSequence>* Anim = Clips.Find(Clip);
	if (!Anim || !*Anim)
	{
		return;
	}
	GetMesh()->PlayAnimation(*Anim, bLoop);
	GetMesh()->SetPlayRate(Rate);
	CurrentClip = Clip;
}

void ADFListenerCharacter::PlayOnce(FName Clip)
{
	const TObjectPtr<UAnimSequence>* Anim = Clips.Find(Clip);
	if (!Anim || !*Anim)
	{
		return;
	}
	PlayClip(Clip, false);
	OneShotLeft = (*Anim)->GetPlayLength();
}

void ADFListenerCharacter::UpdateAnimation(float DeltaSeconds)
{
	if (Clips.Num() == 0)
	{
		return;
	}
	if (OneShotLeft > 0.f)
	{
		OneShotLeft -= DeltaSeconds;
		if (OneShotLeft > 0.f)
		{
			return;
		}
		CurrentClip = NAME_None;
	}
	// clips were authored for these speeds (cm/s): walk 150, stalk 200, run 440, crawl 100
	const float Speed = GetVelocity().Size2D();
	const ADFListenerController* C = Cast<ADFListenerController>(GetController());
	const EDFListenerState State = C ? C->GetState() : EDFListenerState::Patrol;
	if (bIsCrouched && Speed > 10.f)
	{
		PlayClip(TEXT("Crawl"), true, FMath::Clamp(Speed / 100.f, 0.5f, 1.6f));
	}
	else if (Speed > 320.f)
	{
		PlayClip(TEXT("Run"), true, FMath::Clamp(Speed / 440.f, 0.6f, 1.5f));
	}
	else if (Speed > 15.f)
	{
		const bool bStalk = State == EDFListenerState::Stalk || State == EDFListenerState::Search;
		PlayClip(bStalk ? FName(TEXT("Stalk")) : FName(TEXT("Walk")), true,
			FMath::Clamp(Speed / (bStalk ? 200.f : 150.f), 0.5f, 1.6f));
	}
	else
	{
		PlayClip(TEXT("Idle"), true);
	}
}

void ADFListenerCharacter::OnAttack_Implementation()
{
	PlayOnce(TEXT("Attack"));
}

void ADFListenerCharacter::OnClicks_Implementation()
{
	PlayOnce(TEXT("Listen"));
}

void ADFListenerCharacter::OnScreech_Implementation()
{
	PlayOnce(TEXT("Listen"));
}

void ADFListenerCharacter::OnDragOut_Implementation()
{
	PlayOnce(TEXT("Drag"));
}

void ADFListenerCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	UpdateAnimation(DeltaSeconds);
	if (!bCloaked)
	{
		if (!bShown)
		{
			bShown = true;
			SetActorHiddenInGame(false);
		}
		return;
	}
	// cloaked: seen only on 107.9 or at arm's length (the reveal itself is a stencil post-process on the mesh)
	const ADFPlayerCharacter* Player = Cast<ADFPlayerCharacter>(UGameplayStatics::GetPlayerPawn(this, 0));
	const bool bReveal = Player && (Player->Radio->bRevealOn || FVector::Dist(Player->GetActorLocation(), GetActorLocation()) < 220.f);
	if (bReveal != bShown)
	{
		bShown = bReveal;
		SetActorHiddenInGame(!bShown);
	}
}
