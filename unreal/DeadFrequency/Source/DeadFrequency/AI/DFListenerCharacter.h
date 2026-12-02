#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "AI/DFListenerController.h"
#include "DFListenerCharacter.generated.h"

class USkeletalMesh;
class UAnimSequence;

/**
 * The Listener's body. Gameplay lives in ADFListenerController; this pawn carries the mesh, the cloaking rule and
 * the presentation hooks. Without a Blueprint it loads SK_Listener and its eight clips (imported by
 * Tools/build_slice.py) and picks the clip from its speed and AI state: Idle, Walk, Stalk, Run, Crawl, and one-shot
 * Listen, Attack and Drag from the controller's events. An Animation Blueprint can replace this later.
 */
UCLASS()
class DEADFREQUENCY_API ADFListenerCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	ADFListenerCharacter();

	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(EditDefaultsOnly, Category = "Listener|Art") TSoftObjectPtr<USkeletalMesh> BodyMesh;
	/** Folder of the A_Listener_<Clip> animations. */
	UPROPERTY(EditDefaultsOnly, Category = "Listener|Art") FString AnimFolder = TEXT("/Game/DeadFrequency/Characters/Listener/Animations");

	/** How it starts: patrol, dormant, hunt, stalk, watch, ambush, retreat (the story's listener spawn modes). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Listener")
	FName InitialMode = TEXT("patrol");

	/** Containment chapters: visible only on 107.9 MHz or at arm's length. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Listener")
	bool bCloaked = false;

	UFUNCTION(BlueprintImplementableEvent, Category = "Listener") void OnStateChanged(EDFListenerState NewState);
	UFUNCTION(BlueprintNativeEvent, Category = "Listener") void OnAttack();
	/** It heard something and turns its membrane toward it (the clicking). */
	UFUNCTION(BlueprintNativeEvent, Category = "Listener") void OnClicks();
	UFUNCTION(BlueprintNativeEvent, Category = "Listener") void OnScreech();
	/** It speaks in someone else's voice. */
	UFUNCTION(BlueprintImplementableEvent, Category = "Listener") void OnWhisper();
	/** It drags the player out of a hiding place. */
	UFUNCTION(BlueprintNativeEvent, Category = "Listener") void OnDragOut();

protected:
	virtual void BeginPlay() override;
	void OnAttack_Implementation();
	void OnClicks_Implementation();
	void OnScreech_Implementation();
	void OnDragOut_Implementation();

private:
	void PlayClip(FName Clip, bool bLoop, float Rate = 1.f);
	void PlayOnce(FName Clip);
	void UpdateAnimation(float DeltaSeconds);

	UPROPERTY() TMap<FName, TObjectPtr<UAnimSequence>> Clips;
	FName CurrentClip;
	float OneShotLeft = 0.f;
	bool bShown = true;
};
